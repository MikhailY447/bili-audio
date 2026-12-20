"""The whole download engine: two public functions, no printing, no exit codes.

``probe`` reads metadata, ``extract`` downloads one audio track or the whole
video. Both raise :class:`~bili_audio.errors.ExtractError` with a stable
``code``.

Nothing here is Bilibili-specific on purpose: the URL is handed to yt-dlp as
is, so other sites keep working without code changes. Bilibili is simply the
site this project promises to support and tunes for.
"""

from __future__ import annotations

import dataclasses
import pathlib
import re
from collections.abc import Callable

import yt_dlp
from imageio_ffmpeg import get_ffmpeg_exe

from .errors import ExtractError, classify

FORMATS: tuple[str, ...] = ("m4a", "mp3", "opus", "wav", "mp4")
VIDEO_FORMATS = frozenset({"mp4"})
DEFAULT_NAMING = "%(title)s [%(id)s]"

_RATE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([kKmMgG]?)\s*$")
_RATE_UNITS = {"": 1, "k": 1_000, "m": 1_000_000, "g": 1_000_000_000}
_BV_RE = re.compile(r"^BV[0-9A-Za-z]{10}$", re.IGNORECASE)
_AV_RE = re.compile(r"^av(\d+)$", re.IGNORECASE)
_BARE_HOST_RE = re.compile(r"^(?:(?:www|m)\.)?(?:bilibili\.com|b23\.tv)/", re.IGNORECASE)
_LINK_RE = re.compile(
    r"(?P<url>https?://[^\s\"'<>\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]+)"
    r"|(?<![\w-])(?P<id>BV[0-9A-Za-z]{10}|av\d+)(?![\w-])",
    re.IGNORECASE,
)


def normalize_url(value: str) -> str:
    """Accept what people actually paste: BV id, av number, or a bare domain.

    yt-dlp only understands URLs, so a bare ``BV1xx411c7mD`` would otherwise
    fail with "[generic] is not a valid URL".
    """
    text = value.strip()
    if _BV_RE.fullmatch(text):
        return f"https://www.bilibili.com/video/{text}/"
    av = _AV_RE.fullmatch(text)
    if av:
        return f"https://www.bilibili.com/video/av{av.group(1)}/"
    if "://" not in text and _BARE_HOST_RE.match(text):
        return f"https://{text}"
    return text


def find_links(text: str) -> list[str]:
    """Every Bilibili URL / BV / av id inside ``text``, in order, deduplicated.

    Accepts any mix: one per line, several in one line, or a share message
    with a title in front. Non-Bilibili URLs are ignored.
    """
    found: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        if value and value not in seen:
            seen.add(value)
            found.append(value)

    for match in _LINK_RE.finditer(text or ""):
        if match.group("url"):
            url = match.group("url").rstrip("，。、）】,.!?;:)]}")
            lowered = url.lower()
            if "bilibili.com" in lowered or "b23.tv" in lowered:
                add(url)
        else:
            add(match.group("id"))
    return found


@dataclasses.dataclass(frozen=True)
class Extraction:
    """What ``extract`` produced, or the existing file it skipped."""

    file: pathlib.Path
    skipped: bool = False
    title: str | None = None
    duration: float | None = None

    @property
    def size(self) -> int:
        return self.file.stat().st_size


@dataclasses.dataclass(frozen=True)
class Entry:
    """One selectable video inside a link (a single video, a part, an episode)."""

    url: str
    title: str
    duration: float | None = None
    id: str | None = None
    uploader: str | None = None


def parse_rate(value: str | int) -> int:
    """Turn ``"2M"`` / ``"500k"`` / ``2000000`` into bytes per second."""
    if isinstance(value, int):
        if value <= 0:
            raise ExtractError("bad-input", "rate limit must be positive")
        return value
    match = _RATE_RE.match(str(value))
    if not match:
        raise ExtractError("bad-input", f"cannot parse rate limit: {value!r}")
    amount, unit = match.groups()
    rate = int(float(amount) * _RATE_UNITS[unit.lower()])
    if rate <= 0:
        raise ExtractError("bad-input", "rate limit must be positive")
    return rate


def _ffmpeg_location() -> str:
    """The bundled ffmpeg executable itself.

    imageio-ffmpeg ships a versioned filename (``ffmpeg-win-x86_64-v9.exe``),
    so pointing yt-dlp at the *directory* makes it look for a plain
    ``ffmpeg``/``ffmpeg.exe`` and fail. A file path is matched by basename.
    """
    return get_ffmpeg_exe()


def parse_browser(value: str | tuple[str, ...] | None) -> tuple[str, ...] | None:
    """``"edge"`` / ``"edge:Profile 1"`` -> the tuple yt-dlp wants."""
    if not value:
        return None
    if isinstance(value, tuple):
        parts = tuple(str(part) for part in value if part)
    else:
        parts = tuple(part.strip() for part in str(value).split(":", 1) if part.strip())
    return parts or None


def _common_options(
    *,
    cookies: str | None,
    cookies_from_browser: str | tuple[str, ...] | None,
    naming: str,
    safe_names: bool,
) -> dict:
    options: dict = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_retries": 3,
        "http_headers": {"Referer": "https://www.bilibili.com/"},
        "outtmpl": {"default": f"{naming}.%(ext)s"},
    }
    browser = parse_browser(cookies_from_browser)
    if browser:
        # Uses the browser's own logged-in Bilibili session; the user must be
        # able to watch the video in that browser already.
        options["cookiesfrombrowser"] = browser
    elif cookies:
        options["cookiefile"] = cookies
    if safe_names:
        # Windows rules only: strip illegal characters and reserved names but
        # keep the Unicode title. `restrictfilenames` would turn a Chinese
        # title into "_", which is worse than useless here.
        options["windowsfilenames"] = True
    return options


def _download_options(
    out: pathlib.Path,
    fmt: str,
    common: dict,
    *,
    limit_rate: int | None,
    rate_limit: bool,
    hook: Callable[[dict], None] | None = None,
) -> dict:
    options = dict(common)
    options.update(
        {
            "paths": {"home": str(out)},
            "ffmpeg_location": _ffmpeg_location(),
        }
    )
    if fmt in VIDEO_FORMATS:
        # Keep the picture: best video + best audio, muxed into one mp4.
        # `bv*+ba` is what yt-dlp uses for a full video; preferring mp4/m4a
        # first avoids needless transcoding of the DASH streams Bilibili serves.
        options["format"] = "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"
        options["merge_output_format"] = "mp4"
        options["postprocessors"] = [{"key": "FFmpegMetadata", "add_metadata": True}]
    else:
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": fmt,
                # Ignored for m4a: that path remuxes the original AAC stream.
                "preferredquality": "0" if fmt != "mp3" else "320",
            },
            {"key": "FFmpegMetadata", "add_metadata": True},
        ]
    if limit_rate:
        options["ratelimit"] = limit_rate
    if rate_limit:
        options["sleep_interval"] = 1
        options["max_sleep_interval"] = 3
    if hook is not None:
        options["progress_hooks"] = [hook]
        options["postprocessor_hooks"] = [hook]
    return options


def _open(options: dict) -> yt_dlp.YoutubeDL:
    return yt_dlp.YoutubeDL(options)


def _info_of(info: dict | None) -> dict:
    if not isinstance(info, dict):
        raise ExtractError("unavailable", "yt-dlp returned no metadata for this URL")
    return info


def probe(
    url: str,
    *,
    cookies: str | None = None,
    cookies_from_browser: str | tuple[str, ...] | None = None,
) -> dict:
    """Read metadata without downloading anything."""
    url = normalize_url(url)
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
        "http_headers": {"Referer": "https://www.bilibili.com/"},
    }
    browser = parse_browser(cookies_from_browser)
    if browser:
        options["cookiesfrombrowser"] = browser
    elif cookies:
        options["cookiefile"] = cookies
    try:
        with _open(options) as ydl:
            info = _info_of(ydl.extract_info(url, download=False))
    except ExtractError:
        raise
    except yt_dlp.utils.DownloadError as exc:
        raise classify(exc) from exc
    except yt_dlp.utils.YoutubeDLError as exc:
        raise classify(exc) from exc
    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "uploader": info.get("uploader") or info.get("channel"),
        "duration": info.get("duration"),
        "webpage_url": info.get("webpage_url"),
        "is_playlist": info.get("_type") == "playlist",
    }


def list_entries(
    url: str,
    *,
    cookies: str | None = None,
    cookies_from_browser: str | tuple[str, ...] | None = None,
) -> list[Entry]:
    """Read the videos behind a link without downloading anything.

    A single video returns one entry; a multi-part video, playlist or
    collection returns every part with its title and duration.
    """
    url = normalize_url(url)
    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": False,
        "socket_timeout": 30,
        "http_headers": {"Referer": "https://www.bilibili.com/"},
    }
    browser = parse_browser(cookies_from_browser)
    if browser:
        options["cookiesfrombrowser"] = browser
    elif cookies:
        options["cookiefile"] = cookies
    try:
        with _open(options) as ydl:
            info = _info_of(ydl.extract_info(url, download=False))
    except ExtractError:
        raise
    except yt_dlp.utils.YoutubeDLError as exc:
        raise classify(exc) from exc

    if info.get("_type") == "playlist":
        entries: list[Entry] = []
        for index, item in enumerate(info.get("entries") or [], 1):
            if not isinstance(item, dict):
                continue
            target = item.get("webpage_url") or item.get("url") or url
            entries.append(
                Entry(
                    url=str(target),
                    title=str(item.get("title") or f"第 {index} 个"),
                    duration=item.get("duration"),
                    id=item.get("id"),
                    uploader=item.get("uploader") or item.get("channel"),
                )
            )
        return entries
    return [
        Entry(
            url=str(info.get("webpage_url") or url),
            title=str(info.get("title") or "(无标题)"),
            duration=info.get("duration"),
            id=info.get("id"),
            uploader=info.get("uploader") or info.get("channel"),
        )
    ]


def extract(
    url: str,
    out_dir: str | pathlib.Path = ".",
    fmt: str = "m4a",
    *,
    cookies: str | None = None,
    cookies_from_browser: str | tuple[str, ...] | None = None,
    naming: str = DEFAULT_NAMING,
    limit_rate: int | str | None = None,
    rate_limit: bool = True,
    skip_existing: bool = False,
    safe_names: bool = False,
    hook: Callable[[dict], None] | None = None,
) -> Extraction:
    """Download one audio track (or the whole video for ``fmt="mp4"``).

    ``fmt="m4a"`` keeps the original AAC stream (no re-encode); other audio
    formats are transcoded by ffmpeg; ``mp4`` keeps picture and sound.
    ``skip_existing`` costs one extra metadata request but leaves an
    already-downloaded file untouched. ``hook`` receives yt-dlp progress and
    post-processor dictionaries; it must not raise.
    """
    if fmt not in FORMATS:
        raise ExtractError(
            "bad-format", f"unsupported format {fmt!r}; choose one of {', '.join(FORMATS)}"
        )

    rate = parse_rate(limit_rate) if limit_rate else None
    url = normalize_url(url)
    out = pathlib.Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    common = _common_options(
        cookies=cookies,
        cookies_from_browser=cookies_from_browser,
        naming=naming,
        safe_names=safe_names,
    )
    options = _download_options(
        out, fmt, common, limit_rate=rate, rate_limit=rate_limit, hook=hook
    )

    if skip_existing:
        planned, planned_info = _planned(url, options)
        existing = _existing_file(planned)
        if existing is not None:
            return Extraction(
                file=existing,
                skipped=True,
                title=planned_info.get("title"),
                duration=planned_info.get("duration"),
            )

    try:
        with _open(options) as ydl:
            info = _info_of(ydl.extract_info(url, download=True))
            fallback = pathlib.Path(ydl.prepare_filename(info))
    except ExtractError:
        raise
    except yt_dlp.utils.DownloadError as exc:
        raise classify(exc) from exc
    except yt_dlp.utils.YoutubeDLError as exc:
        raise classify(exc) from exc

    final = _final_path(info, fallback)
    return Extraction(
        file=final,
        title=info.get("title"),
        duration=info.get("duration"),
    )


def _planned(url: str, options: dict) -> tuple[pathlib.Path, dict]:
    """Recreate the exact path yt-dlp will write, without downloading.

    The download options are reused so ``paths`` and ``outtmpl`` resolve the
    same way they will during the real download.
    """
    probe_options = dict(options)
    probe_options["skip_download"] = True
    try:
        with _open(probe_options) as ydl:
            info = _info_of(ydl.extract_info(url, download=False))
            return pathlib.Path(ydl.prepare_filename(info)), info
    except ExtractError:
        raise
    except yt_dlp.utils.YoutubeDLError as exc:
        raise classify(exc) from exc


def _existing_file(planned: pathlib.Path) -> pathlib.Path | None:
    if planned.exists():
        return planned
    for candidate in sorted(planned.parent.glob(planned.stem + ".*")):
        if candidate.is_file() and candidate.suffix not in {".part", ".ytdl"}:
            return candidate
    return None


def _final_path(info: dict, fallback: pathlib.Path) -> pathlib.Path:
    """Post-processors rename the file, so trust ``requested_downloads`` first."""
    downloads = info.get("requested_downloads") or []
    for entry in downloads:
        path = entry.get("filepath") if isinstance(entry, dict) else None
        if path and pathlib.Path(path).exists():
            return pathlib.Path(path)
    if fallback.exists():
        return fallback
    for candidate in sorted(fallback.parent.glob(fallback.stem + ".*")):
        if candidate.is_file() and candidate.suffix not in {".part", ".ytdl"}:
            return candidate
    raise ExtractError(
        "missing-output",
        f"the download finished but no audio file was found next to {fallback}",
    )
