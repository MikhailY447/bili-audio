from __future__ import annotations

import pathlib

import pytest
import yt_dlp

from bili_audio import core
from bili_audio.errors import ExtractError, classify


def test_normalize_url_accepts_what_people_paste() -> None:
    bv = "BV1nrCizAE1Z"
    assert core.normalize_url(bv) == f"https://www.bilibili.com/video/{bv}/"
    assert core.normalize_url("av170001") == "https://www.bilibili.com/video/av170001/"
    assert (
        core.normalize_url("bilibili.com/video/BV1nrCizAE1Z")
        == "https://bilibili.com/video/BV1nrCizAE1Z"
    )
    already = f"https://www.bilibili.com/video/{bv}"
    assert core.normalize_url(already) == already


def test_find_links_reads_several_links_in_order_and_dedupes() -> None:
    text = (
        "【一】 https://www.bilibili.com/video/BV1saCezhEDj\n"
        "BV1xx411c7mD 和 av170001\n"
        "https://www.youtube.com/watch?v=abc\n"
        "https://www.bilibili.com/video/BV1saCezhEDj"
    )
    assert core.find_links(text) == [
        "https://www.bilibili.com/video/BV1saCezhEDj",
        "BV1xx411c7mD",
        "av170001",
    ]


def test_find_links_returns_nothing_for_plain_text() -> None:
    assert core.find_links("今天天气不错") == []
    assert core.find_links("") == []


def test_extract_normalizes_bare_bv_before_calling_yt_dlp(
    fake, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
) -> None:
    seen: list[str] = []
    original = fake.extract_info

    def recorder(self: object, url: str, download: bool = False) -> dict:
        seen.append(url)
        return original(self, url, download=download)  # type: ignore[arg-type]

    monkeypatch.setattr(fake, "extract_info", recorder)
    core.extract("BV1nrCizAE1Z", tmp_path)

    assert seen and seen[0] == "https://www.bilibili.com/video/BV1nrCizAE1Z/"


def test_parse_rate_accepts_suffixes_and_integers() -> None:
    assert core.parse_rate("2M") == 2_000_000
    assert core.parse_rate("500k") == 500_000
    assert core.parse_rate("1.5m") == 1_500_000
    assert core.parse_rate(1234) == 1234


@pytest.mark.parametrize("value", ["fast", "0", "-3", "2x"])
def test_parse_rate_rejects_junk(value: object) -> None:
    with pytest.raises(ExtractError) as caught:
        core.parse_rate(value)  # type: ignore[arg-type]
    assert caught.value.code == "bad-input"


def test_extract_rejects_unknown_format(tmp_path: pathlib.Path) -> None:
    with pytest.raises(ExtractError) as caught:
        core.extract("BV1xx411c7mD", tmp_path, "flac")
    assert caught.value.code == "bad-format"


def test_extract_downloads_and_reports_path(fake, tmp_path: pathlib.Path) -> None:
    result = core.extract("BV1xx411c7mD", tmp_path / "out")

    assert result.file == tmp_path / "out" / "测试视频 [BV1xx411c7mD].m4a"
    assert result.file.read_bytes() == b"fake-audio-bytes"
    assert result.title == "测试视频"
    assert result.duration == 61.5
    assert result.skipped is False
    assert result.size == len(b"fake-audio-bytes")


def test_extract_creates_output_directory(fake, tmp_path: pathlib.Path) -> None:
    target = tmp_path / "deep" / "nested"
    assert not target.exists()

    core.extract("BV1xx411c7mD", target)

    assert target.is_dir()


def test_download_options_wire_ffmpeg_and_postprocessors(
    fake, tmp_path: pathlib.Path
) -> None:
    core.extract("BV1xx411c7mD", tmp_path, "mp3")

    options = fake.last_options
    assert options["format"] == "bestaudio/best"
    # The bundled binary has a versioned filename, so yt-dlp must receive the
    # file path rather than its directory.
    assert pathlib.Path(options["ffmpeg_location"]) == pathlib.Path(
        "C:/fake/ffmpeg/ffmpeg.exe"
    )
    codes = [pp["key"] for pp in options["postprocessors"]]
    assert "FFmpegExtractAudio" in codes
    assert options["postprocessors"][0]["preferredcodec"] == "mp3"
    assert options["postprocessors"][0]["preferredquality"] == "320"


def test_mp4_keeps_the_video_and_skips_audio_extraction(
    fake, tmp_path: pathlib.Path
) -> None:
    core.extract("BV1xx411c7mD", tmp_path, "mp4")

    options = fake.last_options
    assert options["format"].startswith("bv*")
    assert options["merge_output_format"] == "mp4"
    codes = [pp["key"] for pp in options["postprocessors"]]
    assert "FFmpegExtractAudio" not in codes
    assert codes == ["FFmpegMetadata"]
    # Still needs ffmpeg, to merge the DASH streams into one file.
    assert pathlib.Path(options["ffmpeg_location"]) == pathlib.Path(
        "C:/fake/ffmpeg/ffmpeg.exe"
    )


def test_formats_include_mp4(fake) -> None:
    assert "mp4" in core.FORMATS
    assert "mp4" in core.VIDEO_FORMATS
    assert "mp3" not in core.VIDEO_FORMATS


def test_parse_browser() -> None:
    assert core.parse_browser("edge") == ("edge",)
    assert core.parse_browser("edge:Profile 1") == ("edge", "Profile 1")
    assert core.parse_browser(("firefox",)) == ("firefox",)
    assert core.parse_browser(None) is None
    assert core.parse_browser("") is None


def test_cookies_from_browser_reaches_yt_dlp(fake, tmp_path: pathlib.Path) -> None:
    core.extract("BV1xx411c7mD", tmp_path, cookies_from_browser="edge")
    assert fake.last_options["cookiesfrombrowser"] == ("edge",)


def test_probe_accepts_cookies_from_browser(fake) -> None:
    core.probe("BV1xx411c7mD", cookies_from_browser="chrome")
    assert fake.last_options["cookiesfrombrowser"] == ("chrome",)


def test_list_entries_returns_a_single_video_as_one_row(fake) -> None:
    entries = core.list_entries("BV1xx411c7mD")

    assert len(entries) == 1
    assert entries[0] == core.Entry(
        url="https://www.bilibili.com/video/BV1xx411c7mD",
        title="测试视频",
        duration=61.5,
        id="BV1xx411c7mD",
        uploader="UP主",
    )
    assert fake.last_options["noplaylist"] is False


def test_list_entries_expands_playlist_parts(fake) -> None:
    fake.plan = {
        "_type": "playlist",
        "entries": [
            {
                "webpage_url": "https://www.bilibili.com/video/BV1xx411c7mD?p=1",
                "title": "第一 P",
                "duration": 10.0,
                "id": "BV1xx411c7mD_p1",
            },
            {
                "url": "https://www.bilibili.com/video/BV1xx411c7mD?p=2",
                "title": "第二 P",
                "duration": 20.0,
            },
            None,
        ],
    }

    entries = core.list_entries("https://www.bilibili.com/video/BV1xx411c7mD")

    assert [(entry.url, entry.title, entry.duration) for entry in entries] == [
        ("https://www.bilibili.com/video/BV1xx411c7mD?p=1", "第一 P", 10.0),
        ("https://www.bilibili.com/video/BV1xx411c7mD?p=2", "第二 P", 20.0),
    ]


def test_hook_is_wired_into_yt_dlp_options(
    fake, tmp_path: pathlib.Path
) -> None:
    seen: list[dict] = []

    core.extract("BV1xx411c7mD", tmp_path, hook=seen.append)

    options = fake.last_options
    assert options["progress_hooks"] == [seen.append]
    assert options["postprocessor_hooks"] == [seen.append]


def test_safe_names_keeps_unicode_but_applies_windows_rules(
    fake, tmp_path: pathlib.Path
) -> None:
    core.extract("BV1xx411c7mD", tmp_path, safe_names=True)

    options = fake.last_options
    assert options["windowsfilenames"] is True
    # ASCII-only mode would rename a Chinese title to "_", so it must stay off.
    assert "restrictfilenames" not in options


def test_skip_existing_returns_existing_file(fake, tmp_path: pathlib.Path) -> None:
    first = core.extract("BV1xx411c7mD", tmp_path)
    second = core.extract("BV1xx411c7mD", tmp_path, skip_existing=True)

    assert second.file == first.file
    assert second.skipped is True
    assert second.title == "测试视频"


def test_missing_output_is_reported(fake, tmp_path: pathlib.Path) -> None:
    fake.write_file = False
    fake.requested = False

    with pytest.raises(ExtractError) as caught:
        core.extract("BV1xx411c7mD", tmp_path)

    assert caught.value.code == "missing-output"


def test_falls_back_to_glob_when_yt_dlp_renames(
    fake, tmp_path: pathlib.Path
) -> None:
    # The post-processor changed the extension, so the planned path is gone.
    fake.plan["filename"] = "audio.m4a"
    fake.written_name = "audio.mp3"
    fake.requested = False

    result = core.extract("BV1xx411c7mD", tmp_path, skip_existing=False)

    assert result.file.name == "audio.mp3"


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("ERROR: This video is unavailable", "unavailable"),
        ("This video may be deleted or geo-restricted", "unavailable"),
        # yt-dlp words a private video as "sign in if you've been granted
        # access", and the fix really is a cookie, so it maps to auth.
        ("ERROR: Private video. Sign in if you've been granted access", "auth-required"),
        ("ERROR: This video is only available to members", "auth-required"),
        ("HTTP Error 412: Precondition Failed", "rate-limited"),
        ("Unable to download webpage: timeout", "network"),
        ("Unsupported URL: https://example.com/x", "bad-input"),
        ("something odd happened", "unknown"),
    ],
)
def test_classify_maps_known_failures(message: str, code: str) -> None:
    assert classify(RuntimeError(message)).code == code


def test_download_error_becomes_extract_error(fake, tmp_path: pathlib.Path) -> None:
    fake.error = yt_dlp.utils.DownloadError("ERROR: This video is unavailable")

    with pytest.raises(ExtractError) as caught:
        core.extract("BV1xx411c7mD", tmp_path)

    assert caught.value.code == "unavailable"
    assert "unavailable" in str(caught.value)


def test_probe_reads_metadata_without_downloading(
    fake, tmp_path: pathlib.Path
) -> None:
    info = core.probe("BV1xx411c7mD")

    assert info["title"] == "测试视频"
    assert info["uploader"] == "UP主"
    assert info["duration"] == 61.5
    assert info["is_playlist"] is False
    assert not (tmp_path / "测试视频 [BV1xx411c7mD].m4a").exists()
