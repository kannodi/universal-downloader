"""Classify input using hostname boundaries rather than substring matches."""

from urllib.parse import urlsplit

# Ordered longest-suffix-first is not required: matching is exact host or dotted suffix.
SITE_DOMAINS: tuple[tuple[str, str], ...] = (
    ("spotify.com", "spotify"),
    ("youtube.com", "youtube"),
    ("youtu.be", "youtube"),
    ("youtube-nocookie.com", "youtube"),
    ("twitter.com", "twitter"),
    ("x.com", "twitter"),
    ("t.co", "twitter"),
    ("fxtwitter.com", "twitter"),
    ("vxtwitter.com", "twitter"),
    ("tiktok.com", "tiktok"),
    ("vm.tiktok.com", "tiktok"),
    ("instagram.com", "instagram"),
    ("instagr.am", "instagram"),
    ("facebook.com", "facebook"),
    ("fb.watch", "facebook"),
    ("fb.com", "facebook"),
    ("reddit.com", "reddit"),
    ("redd.it", "reddit"),
    ("twitch.tv", "twitch"),
    ("vimeo.com", "vimeo"),
    ("dailymotion.com", "dailymotion"),
    ("dai.ly", "dailymotion"),
    ("soundcloud.com", "soundcloud"),
)

# Sites that routinely gate media behind a logged-in session.
LOGIN_GATED_SITES = frozenset({"twitter", "instagram", "facebook"})


def detect_url_type(value: str) -> str:
    """Return a site key ('youtube', 'twitter', ...), 'search', 'other' or 'invalid'."""
    value = value.strip()
    if not value:
        return "invalid"
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"}:
            return "invalid" if "://" in value else "search"
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return "invalid"
    if not host:
        return "invalid"
    for domain, kind in SITE_DOMAINS:
        if host == domain or host.endswith("." + domain):
            return kind
    return "other"


def site_label(url_type: str) -> str:
    """Human readable site name used in status messages."""
    return {
        "youtube": "YouTube", "spotify": "Spotify", "twitter": "X (Twitter)",
        "tiktok": "TikTok", "instagram": "Instagram", "facebook": "Facebook",
        "reddit": "Reddit", "twitch": "Twitch", "vimeo": "Vimeo",
        "dailymotion": "Dailymotion", "soundcloud": "SoundCloud",
    }.get(url_type, "el sitio")
