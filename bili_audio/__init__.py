"""Extract the audio track of a Bilibili video, with ffmpeg bundled."""

from .core import (
    DEFAULT_NAMING,
    FORMATS,
    Extraction,
    extract,
    find_links,
    normalize_url,
    parse_rate,
    probe,
)
from .errors import ExtractError

__version__ = "0.8.3"

__all__ = [
    "DEFAULT_NAMING",
    "FORMATS",
    "ExtractError",
    "Extraction",
    "__version__",
    "extract",
    "find_links",
    "normalize_url",
    "parse_rate",
    "probe",
]
