"""Translate raw yt-dlp failures into actionable Spanish messages.

yt-dlp reports extraction problems as long English strings. Showing them raw
leaves the user with no idea of what to do, so every known class of failure is
mapped to a short instruction.
"""

from __future__ import annotations

import re
from typing import Optional

from src.urls import LOGIN_GATED_SITES, site_label

# (pattern, message template). {site} is replaced with the site label.
_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"no video could be found in this tweet", re.I),
     "Ese post de X no expone ningún vídeo público: suele ser contenido sensible, "
     "de una cuenta protegida o un post citado/eliminado. Elige tu navegador en 🍪 "
     "(cookies) para descargarlo con tu sesión, o usa el enlace del post original que "
     "contiene el vídeo."),
    (re.compile(r"(sign in to confirm|login required|requested content is not available|"
                r"this video is only available for registered users|account is required|"
                r"log in|rate-limit reached|requires authentication|use --cookies)", re.I),
     "{site} exige una sesión iniciada para este contenido. Selecciona tu navegador en "
     "🍪 (cookies) y vuelve a analizar la URL."),
    (re.compile(r"(private video|this video is private|is private)", re.I),
     "El contenido es privado. Sólo se puede descargar con una cuenta que tenga acceso "
     "(elige tu navegador en 🍪 cookies)."),
    (re.compile(r"(video unavailable|has been removed|no longer available|does not exist|"
                r"not found|404|tweet is unavailable|account.*suspend|deleted)", re.I),
     "El contenido ya no existe o fue eliminado en {site}. Comprueba la URL."),
    (re.compile(r"(geo.?restrict|not available in your country|blocked it in your country)", re.I),
     "{site} bloquea este contenido en tu país."),
    (re.compile(r"(age.?restrict|confirm your age|inappropriate for some users)", re.I),
     "Contenido con restricción de edad: selecciona tu navegador en 🍪 (cookies) para "
     "usar tu sesión."),
    (re.compile(r"(unsupported url|unable to extract|no suitable extractor|"
                r"is not a valid url)", re.I),
     "No se reconoce esa URL como contenido descargable. Pega el enlace directo al "
     "vídeo o post."),
    (re.compile(r"(urlopen error|timed out|timeout|connection reset|temporary failure|"
                r"name or service not known|network is unreachable|getaddrinfo)", re.I),
     "Fallo de red al contactar con {site}. Revisa tu conexión y reinténtalo."),
    (re.compile(r"(ffmpeg|ffprobe).{0,40}(not found|no such file|missing)", re.I),
     "Falta ffmpeg. Instálalo desde el botón de dependencias de la app."),
    (re.compile(r"could not copy .* cookie database|cookies.*(locked|in use)", re.I),
     "No se pudo leer las cookies del navegador: ciérralo por completo y reinténtalo."),
    (re.compile(r"no space left|disk full", re.I),
     "No queda espacio en disco en la carpeta de destino."),
)

_PREFIX = re.compile(r"^ERROR:\s*(\[[^\]]+\]\s*)?([^:]{1,40}:\s*)?", re.I)


def clean_message(error: object) -> str:
    """Strip yt-dlp's 'ERROR: [extractor] id:' noise from a message."""
    text = str(error).strip().replace("\n", " ")
    text = _PREFIX.sub("", text, count=1)
    text = re.sub(r"\s*\(caused by .*", "", text)
    text = re.sub(r"\s*;\s*please report this issue.*", "", text, flags=re.I)
    return text.strip() or "Error desconocido"


def friendly_error(error: object, url_type: str = "other") -> str:
    """Return an actionable message for a yt-dlp/network failure."""
    raw = str(error)
    label = site_label(url_type)
    for pattern, template in _RULES:
        if pattern.search(raw):
            return template.format(site=label)
    message = clean_message(raw)
    if url_type in LOGIN_GATED_SITES:
        return (f"{message}. En {label} muchos contenidos requieren sesión: prueba a "
                f"elegir tu navegador en 🍪 (cookies).")
    return message


def needs_cookies(error: object) -> bool:
    """True when the failure is the kind that browser cookies usually fix."""
    raw = str(error)
    return bool(_RULES[0][0].search(raw) or _RULES[1][0].search(raw)
                or _RULES[2][0].search(raw) or _RULES[5][0].search(raw))


def safe_print(message: str) -> None:
    """print() that cannot crash on consoles with a narrow code page (Windows cp1252)."""
    try:
        print(message)
    except UnicodeEncodeError:
        import sys
        encoding = (getattr(sys.stdout, "encoding", None) or "ascii")
        try:
            print(message.encode(encoding, errors="replace").decode(encoding, errors="replace"))
        except Exception:
            pass
    except Exception:
        pass


def describe_failure(error: object, url_type: str = "other") -> Optional[str]:
    """Alias kept for callers that want None on an empty error."""
    if error is None:
        return None
    return friendly_error(error, url_type)
