"""Extract the audio track of a Bilibili video, with ffmpeg bundled."""

from .core import (
    DEFAULT_NAMING,
    FORMATS,
    Entry,
    Extraction,
    extract,
    find_links,
    list_entries,
    normalize_url,
    parse_rate,
    probe,
)
from .errors import ExtractError

__version__ = "0.8.4"

__all__ = [
    "DEFAULT_NAMING",
    "FORMATS",
    "ExtractError",
    "Entry",
    "Extraction",
    "__version__",
    "extract",
    "find_links",
    "list_entries",
    "normalize_url",
    "parse_rate",
    "probe",
]
