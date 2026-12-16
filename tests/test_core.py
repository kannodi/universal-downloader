"""Offline regression tests. Run with python -m unittest discover -s tests -v."""

import contextlib
import json
import io
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, patch

from src.config import Config, DEFAULTS
from src.runtime import binary_path, ydl_options, prune_cache
from src.urls import detect_url_type, site_label
from src.errors import friendly_error, clean_message, needs_cookies, safe_print
from src.spotify_downloader import SpotifyDownloader, is_spotify_url
from src.video_downloader import VideoDownloader, StripAudioPP
from src.gui.controller import DownloadController
from src.dependency_checker import install_ffmpeg
import yt_dlp


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_invalid_json_and_non_object_use_defaults(self):
        for text in ('{broken', '[]', 'null', '42'):
            with self.subTest(text=text):
                (self.directory / 'config.json').write_text(text, encoding='utf-8')
                self.assertEqual(Config(self.directory).get('theme'), DEFAULTS['theme'])

    def test_partial_preferences_merge_and_round_trip(self):
        (self.directory / 'config.json').write_text('{"theme": "light"}', encoding='utf-8')
        config = Config(self.directory)
        self.assertEqual(config.get('theme'), 'light')
        self.assertEqual(config.get('default_video_format'), 'mp4')
        config.set('last_download_path', 'Música')
        self.assertEqual(Config(self.directory).get('last_download_path'), 'Música')

    def test_failed_replace_preserves_previous_file_and_cleans_temp(self):
        config = Config(self.directory)
        config.set('theme', 'light')
        with patch('src.config.os.replace', side_effect=OSError('locked')):
            with self.assertRaises(OSError):
                config.set('theme', 'dark')
        self.assertEqual(json.loads(config.config_file.read_text())['theme'], 'light')
        self.assertEqual(list(self.directory.iterdir()), [config.config_file])


class UrlTests(unittest.TestCase):
    def test_input_types_and_hostname_boundaries(self):
        cases = {
            '': 'invalid', '  ': 'invalid', 'song title': 'search',
            ' https://youtu.be/123 ': 'youtube',
            'https://music.youtube.com/watch?v=123': 'youtube',
            'HTTPS://OPEN.SPOTIFY.COM/track/123': 'spotify',
            'https://spotify.com.attacker.test/track/123': 'other',
            'https://x.com/user/status/1336376010267381760': 'twitter',
            'https://twitter.com/user/status/1': 'twitter',
            'https://mobile.twitter.com/user/status/1': 'twitter',
            'https://www.tiktok.com/@a/video/1': 'tiktok',
            'https://www.instagram.com/reel/abc/': 'instagram',
            'https://www.reddit.com/r/a/comments/b/c/': 'reddit',
            'https://x.com.attacker.test/user/status/1': 'other',
            'https://example.org/?q=youtube.com': 'other',
            'https://youtube.com@example.org/': 'other',
            'https://': 'invalid', 'https://[invalid': 'invalid',
            'ftp://example.org/file': 'invalid',
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(detect_url_type(value), expected)
        self.assertFalse(is_spotify_url('https://example.org/spotify.com/track/abc'))


class RuntimeTests(unittest.TestCase):
    def test_local_binary_does_not_depend_on_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
            (Path(directory) / executable).touch()
            with patch('src.runtime.BIN_DIR', Path(directory)):
                self.assertEqual(binary_path('ffmpeg'), str(Path(directory) / executable))
                self.assertEqual(ydl_options()['ffmpeg_location'], directory)

    def test_shared_cookie_options_and_no_mutation(self):
        original = {'quiet': False}
        with patch('src.runtime.config.get', return_value='firefox'):
            options = ydl_options(original)
        self.assertEqual(options['cookiesfrombrowser'], ('firefox',))
        self.assertEqual(original, {'quiet': False})
        self.assertNotIn('nocheckcertificate', options)

    def test_parallel_fragments_are_clamped_and_retries_configured(self):
        with patch('src.runtime.config.get', side_effect=lambda key, default=None:
                   {'concurrent_fragments': 99, 'browser_cookies': 'none'}.get(key, default)):
            options = ydl_options()
        self.assertEqual(options['concurrent_fragment_downloads'], 16)
        self.assertGreaterEqual(options['socket_timeout'], 15)
        self.assertGreaterEqual(options['fragment_retries'], 5)
        with patch('src.runtime.config.get', side_effect=lambda key, default=None:
                   {'concurrent_fragments': 'abc', 'browser_cookies': 'none'}.get(key, default)):
            self.assertEqual(ydl_options()['concurrent_fragment_downloads'], 4)
        # Explicit caller options still win.
        with patch('src.runtime.config.get', return_value='none'):
            self.assertEqual(ydl_options({'socket_timeout': 3})['socket_timeout'], 3)

    def test_prune_cache_removes_only_stale_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'video').mkdir()
            stale = root / 'video' / 'old.mp4'
            fresh = root / 'video' / 'new.mp4'
            stale.touch(); fresh.touch()
            os.utime(stale, (0, 0))
            with patch('src.runtime.CACHE_DIR', root):
                self.assertEqual(prune_cache(), 1)
            self.assertFalse(stale.exists())
            self.assertTrue(fresh.exists())
            with patch('src.runtime.CACHE_DIR', root / 'missing'):
                self.assertEqual(prune_cache(), 0)

    def test_ffmpeg_installer_validates_archive_and_extracts_only_binaries(self):
        for names, expected in ((['ffmpeg.exe'], False), (['ffmpeg.exe', 'ffprobe.exe'], True)):
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, 'w') as output:
                for name in names:
                    output.writestr(f'release/bin/{name}', b'binary')
                output.writestr('../unwanted.txt', b'ignored')
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory, \
                 patch('src.dependency_checker.sys.platform', 'win32'), \
                 patch('src.dependency_checker.BIN_DIR', Path(directory)), \
                 patch('urllib.request.urlopen', return_value=io.BytesIO(archive.getvalue())):
                success, message = install_ffmpeg()
                self.assertEqual(success, expected, message)
                self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), sorted(names) if expected else [])


class DownloadTests(unittest.TestCase):
    def test_error_result_and_empty_success_are_failures(self):
        for result in (1, 0):
            with self.subTest(result=result), patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
                factory.return_value.__enter__.return_value.download.return_value = result
                downloader = VideoDownloader()
                self.assertFalse(downloader.download_video('https://example.org', '.'))
                self.assertFalse(downloader.download_audio('https://example.org', '.'))

    def test_success_requires_final_post_hook(self):
        with patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
            ydl = factory.return_value.__enter__.return_value
            ydl.download.side_effect = lambda urls: (ydl.add_post_hook.call_args.args[0]('final.mp3'), 0)[1]
            downloader = VideoDownloader()
            self.assertTrue(downloader.download_audio('https://example.org', '.'))
            self.assertEqual(downloader.last_downloaded_file, 'final.mp3')

    def test_download_exception_reports_failure(self):
        callback = MagicMock()
        with patch('src.video_downloader.yt_dlp.YoutubeDL', side_effect=RuntimeError('network failed')):
            self.assertFalse(VideoDownloader(callback).download_audio('https://example.org', '.'))
        self.assertEqual(callback.call_args.args[0]['error'], 'network failed')

    def test_duration_cap_is_configurable_and_off_by_default(self):
        downloader = VideoDownloader()
        # No cap by default: long videos used to be rejected silently.
        with patch('src.video_downloader.config.get', return_value=0):
            self.assertIsNone(downloader._duration_filter({'duration': 99999}, incomplete=False))
        with patch('src.video_downloader.config.get', return_value=30):
            self.assertIsNotNone(downloader._duration_filter({'duration': 1801}, incomplete=False))
            self.assertIsNone(downloader._duration_filter({'duration': 1800}, incomplete=False))
        with patch('src.video_downloader.config.get', return_value='no-number'):
            self.assertIsNone(downloader._duration_filter({'duration': 99999}, incomplete=False))

    def test_info_cache_avoids_a_second_extraction(self):
        VideoDownloader.clear_info_cache()
        self.addCleanup(VideoDownloader.clear_info_cache)
        with patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
            factory.return_value.__enter__.return_value.extract_info.return_value = {'title': 'T'}
            downloader = VideoDownloader()
            self.assertEqual(downloader.get_video_info('https://example.org')['title'], 'T')
            self.assertEqual(downloader.get_video_info('https://example.org')['title'], 'T')
            self.assertEqual(factory.call_count, 1)

    def test_twitter_extraction_retries_with_syndication_api(self):
        VideoDownloader.clear_info_cache()
        self.addCleanup(VideoDownloader.clear_info_cache)
        url = 'https://x.com/u/status/1'
        with patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
            extract = factory.return_value.__enter__.return_value.extract_info
            extract.side_effect = [yt_dlp.utils.DownloadError('No video could be found in this tweet'),
                                   {'title': 'from syndication'}]
            info = VideoDownloader().get_video_info(url)
        self.assertEqual(info['title'], 'from syndication')
        used = factory.call_args.args[0]
        self.assertEqual(used['extractor_args'], {'twitter': {'api': ['syndication']}})
        self.assertEqual(VideoDownloader._retry_options('https://youtu.be/x'), [])

    def test_failed_info_records_actionable_reason(self):
        VideoDownloader.clear_info_cache()
        self.addCleanup(VideoDownloader.clear_info_cache)
        with patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
            factory.return_value.__enter__.return_value.extract_info.side_effect = \
                yt_dlp.utils.DownloadError('ERROR: [twitter] 1: No video could be found in this tweet')
            downloader = VideoDownloader()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(downloader.get_playlist_info('https://x.com/u/status/1'))
        self.assertIn('cookies', downloader.last_error.lower())

    def test_cancellation_is_not_swallowed_or_retried(self):
        with patch('src.video_downloader.yt_dlp.YoutubeDL') as factory:
            factory.return_value.__enter__.return_value.download.side_effect = \
                yt_dlp.utils.DownloadCancelled('cancelado')
            with self.assertRaises(yt_dlp.utils.DownloadCancelled):
                VideoDownloader().download_video('https://x.com/u/status/1', '.')
            self.assertEqual(factory.call_count, 1)

    def test_spotify_options_are_usable_without_os_name_error(self):
        downloader = SpotifyDownloader()
        self.addCleanup(downloader._session.close)
        self.assertIn('quiet', downloader._get_base_opts())
        self.assertIsNone(downloader._extract_spotify_id('https://example.org/spotify.com/track/abc'))

    def test_spotify_rejects_failed_download(self):
        downloader = SpotifyDownloader()
        self.addCleanup(downloader._session.close)
        with patch.object(downloader, '_search_youtube', return_value={'id': '123', 'title': 'Song'}), \
             patch('src.spotify_downloader.yt_dlp.YoutubeDL') as factory:
            factory.return_value.__enter__.return_value.download.return_value = 1
            success, message = downloader.download('https://open.spotify.com/track/abc', '.', search_query='Song')
        self.assertFalse(success)
        self.assertIn('archivo', message)

    def test_ffmpeg_failure_propagates_from_postprocessor(self):
        with tempfile.TemporaryDirectory() as directory:
            media = Path(directory) / 'video.mkv'
            media.touch()
            with patch('src.video_downloader.subprocess.run', side_effect=OSError('ffmpeg missing')):
                with self.assertRaises(yt_dlp.utils.PostProcessingError):
                    StripAudioPP().run({'filepath': str(media)})


class ErrorMessageTests(unittest.TestCase):
    def test_known_failures_become_actionable_advice(self):
        cases = {
            'ERROR: [twitter] 1: No video could be found in this tweet': 'cookies',
            'ERROR: Sign in to confirm you are not a bot': 'cookies',
            'ERROR: Private video. Sign in if you have been granted access': 'privado',
            'ERROR: Video unavailable': 'ya no existe',
            'ERROR: This video is not available in your country': 'país',
            'ERROR: Unsupported URL: https://example.org': 'No se reconoce',
            'ERROR: unable to download video data: urlopen error timed out': 'conexión',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertIn(expected, friendly_error(raw, 'twitter'))

    def test_unknown_failure_keeps_detail_and_adds_hint_for_gated_sites(self):
        message = friendly_error('ERROR: [twitter] 99: something odd happened', 'twitter')
        self.assertIn('something odd happened', message)
        self.assertIn('cookies', message)
        self.assertEqual(friendly_error('something odd happened', 'youtube'),
                         'something odd happened')

    def test_prefix_and_trailing_noise_are_stripped(self):
        self.assertEqual(
            clean_message('ERROR: [twitter] 123: boom (caused by <HTTPError 404>); please report this issue'),
            'boom')
        self.assertEqual(clean_message(''), 'Error desconocido')

    def test_cookie_detection_and_safe_print(self):
        self.assertTrue(needs_cookies('ERROR: Sign in to confirm you are not a bot'))
        self.assertFalse(needs_cookies('ERROR: No space left on device'))
        with contextlib.redirect_stdout(io.StringIO()):
            safe_print('emoji 🎵 that cp1252 cannot encode')  # must not raise
        self.assertEqual(site_label('twitter'), 'X (Twitter)')


class ControllerTests(unittest.TestCase):
    def test_error_callback_survives_exception_scope(self):
        ui = MagicMock()
        ui.url_frame.get_url.return_value = 'https://example.org'
        queued = []
        ui.post.side_effect = queued.append
        controller = DownloadController(ui)
        self.addCleanup(controller.spotify_downloader._session.close)
        with patch.object(controller.video_downloader, 'get_playlist_info', side_effect=RuntimeError('metadata failed')), \
             patch('src.gui.controller.threading.Thread') as thread:
            thread.side_effect = lambda **kwargs: MagicMock(start=kwargs['target'])
            controller.analyze_url()
        for callback in queued:
            callback()
        ui._update_status.assert_any_call('Error: metadata failed', 'error')
        self.assertFalse(controller._is_analyzing)

    def test_failed_analysis_reports_the_reason_instead_of_success(self):
        ui = MagicMock()
        ui.url_frame.get_url.return_value = 'https://x.com/u/status/1'
        ui.format_frame.download_type.get.return_value = 'video'
        queued = []
        ui.post.side_effect = queued.append
        controller = DownloadController(ui)
        self.addCleanup(controller.spotify_downloader._session.close)
        controller.video_downloader.last_error = 'Ese post de X requiere sesión'
        with patch.object(controller.video_downloader, 'get_playlist_info', return_value=None), \
             patch('src.gui.controller.threading.Thread') as thread:
            thread.side_effect = lambda **kwargs: MagicMock(start=kwargs['target'])
            controller.analyze_url()
        for callback in queued:
            callback()
        statuses = [call.args[0] for call in ui._update_status.call_args_list]
        self.assertTrue(any('requiere sesión' in text for text in statuses), statuses)
        self.assertNotIn('Análisis completado', statuses)

    def test_worker_threads_never_touch_tkinter_after(self):
        """after() off the main thread raises 'main thread is not in main loop'."""
        ui = MagicMock()
        ui.url_frame.get_url.return_value = 'https://x.com/u/status/1'
        ui.format_frame.download_type.get.return_value = 'video'
        controller = DownloadController(ui)
        self.addCleanup(controller.spotify_downloader._session.close)
        with patch.object(controller.video_downloader, 'get_playlist_info', return_value=None), \
             patch('src.gui.controller.threading.Thread') as thread:
            thread.side_effect = lambda **kwargs: MagicMock(start=kwargs['target'])
            controller.analyze_url()
        ui.after.assert_not_called()
        self.assertTrue(ui.post.called)

    def test_cookie_hint_is_added_once_for_gated_sites(self):
        with patch('src.gui.controller.config.get', return_value='none'):
            hinted = DownloadController._with_cookie_hint('Fallo', 'twitter')
            self.assertIn('🍪', hinted)
            self.assertEqual(DownloadController._with_cookie_hint('usa cookies', 'twitter'),
                             'usa cookies')
            self.assertEqual(DownloadController._with_cookie_hint('Fallo', 'youtube'), 'Fallo')
        with patch('src.gui.controller.config.get', return_value='chrome'):
            self.assertEqual(DownloadController._with_cookie_hint('Fallo', 'twitter'), 'Fallo')

    def test_duplicate_download_is_ignored(self):
        ui = MagicMock()
        controller = DownloadController(ui)
        self.addCleanup(controller.spotify_downloader._session.close)
        controller._is_downloading = True
        controller.start_download()
        ui.url_frame.get_url.assert_not_called()


if __name__ == '__main__':
    unittest.main()
