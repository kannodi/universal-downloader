"""Shared executable discovery and yt-dlp runtime options.

Paths are anchored to the source tree, independently of the launch directory.
"""

from pathlib import Path
import os
import sys
import tempfile
import time

from src.config import config

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = PROJECT_ROOT / "bin"

# Previews used to land in hidden folders next to whatever directory the app was
# launched from, which left junk in the user's tree and broke when that path was
# read-only. Keep them in one place that is safe to wipe.
CACHE_DIR = Path(tempfile.gettempdir()) / "universal_downloader_cache"
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60


def prune_cache(max_age_seconds: int = CACHE_MAX_AGE_SECONDS) -> int:
    """Delete preview files older than max_age_seconds. Returns files removed."""
    if not CACHE_DIR.is_dir():
        return 0
    cutoff = time.time() - max_age_seconds
    removed = 0
    for path in CACHE_DIR.rglob("*"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def binary_path(name: str, custom_location: str | None = None) -> str:
    executable = f"{name}.exe" if sys.platform == "win32" else name
    if custom_location:
        custom = Path(custom_location)
        candidate = custom / executable if custom.is_dir() else custom.with_name(executable)
        if candidate.is_file():
            return str(candidate)
    candidate = BIN_DIR / executable
    return str(candidate) if candidate.is_file() else name


# Tuned for throughput and for surviving flaky CDNs. yt-dlp downloads DASH/HLS
# fragments one by one by default, which is the main bottleneck on YouTube and
# X; fetching several at a time is a large speed win on the same bandwidth.
NETWORK_DEFAULTS = {
    "quiet": True,
    "no_warnings": True,
    "noprogress": True,
    "socket_timeout": 15,
    "retries": 5,
    "fragment_retries": 10,
    "extractor_retries": 3,
    "retry_sleep_functions": {"http": lambda n: min(2 ** n, 10)},
    "concurrent_fragment_downloads": 4,
    "http_chunk_size": 10 * 1024 * 1024,
    "skip_unavailable_fragments": True,
}


def ydl_options(defaults: dict | None = None) -> dict:
    """Return fresh options shared by downloaders and previews."""
    options = dict(NETWORK_DEFAULTS)
    fragments = config.get("concurrent_fragments", 4)
    try:
        fragments = max(1, min(16, int(fragments)))
    except (TypeError, ValueError):
        fragments = 4
    options["concurrent_fragment_downloads"] = fragments
    options.update(defaults or {})
    browser = config.get("browser_cookies", "none")
    if browser != "none":
        options["cookiesfrombrowser"] = (browser,)
    executable = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    if (BIN_DIR / executable).is_file():
        options["ffmpeg_location"] = str(BIN_DIR)
    return options
