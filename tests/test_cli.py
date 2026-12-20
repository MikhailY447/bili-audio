from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

import bili_audio.cli as cli
from bili_audio.core import Extraction
from bili_audio.errors import ExtractError


def test_dry_run_prints_title(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli,
        "probe",
        lambda url, **kwargs: {"title": "测试视频", "duration": 61.5},
    )

    assert cli.main(["BV1xx411c7mD", "--dry-run"]) == 0


def test_mp4_format_is_passed_through(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: dict = {}
    produced = tmp_path / "video.mp4"
    produced.write_bytes(b"1234")

    def fake_extract(url: str, out, fmt: str, **kwargs: object) -> Extraction:
        seen.update(url=url, out=out, fmt=fmt)
        return Extraction(file=produced, title="t", duration=5.0)

    monkeypatch.setattr(cli, "extract", fake_extract)

    assert cli.main(["BV1xx411c7mD", "-f", "mp4", "--json"]) == 0
    assert seen["fmt"] == "mp4"


def test_cookies_from_browser_reaches_extract(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: dict = {}
    produced = tmp_path / "a.mp3"
    produced.write_bytes(b"1234")

    def fake_extract(url: str, out, fmt: str, **kwargs: object) -> Extraction:
        seen.update(kwargs)
        return Extraction(file=produced)

    monkeypatch.setattr(cli, "extract", fake_extract)

    assert cli.main(["BV1xx411c7mD", "--cookies-from-browser", "edge", "-q"]) == 0
    assert seen["cookies_from_browser"] == "edge"


def test_cookies_from_browser_reaches_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict = {}

    def fake_probe(url: str, **kwargs: object) -> dict:
        seen.update(kwargs)
        return {"title": "测试视频", "duration": 61.5}

    monkeypatch.setattr(cli, "probe", fake_probe)

    assert cli.main(["BV1xx411c7mD", "--cookies-from-browser", "edge", "--dry-run"]) == 0
    assert seen["cookies_from_browser"] == "edge"


def test_two_links_are_downloaded_in_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    files = []
    for index in range(2):
        produced = tmp_path / f"file{index}.mp3"
        produced.write_bytes(b"x")
        files.append(produced)
    calls: list[str] = []

    def fake_extract(url: str, out, fmt: str, **kwargs: object) -> Extraction:
        calls.append(url)
        return Extraction(file=files[len(calls) - 1])

    monkeypatch.setattr(cli, "extract", fake_extract)

    assert cli.main(["BV1saCezhEDj", "BV1xx411c7mD", "-q"]) == 0
    assert calls == ["BV1saCezhEDj", "BV1xx411c7mD"]
    assert capsys.readouterr().out.splitlines() == [str(files[0]), str(files[1])]


def test_batch_file_links_are_queued(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    links = tmp_path / "links.txt"
    links.write_text(
        "【标题】 https://www.bilibili.com/video/BV1saCezhEDj\nBV1xx411c7mD\n",
        encoding="utf-8",
    )
    seen: list[str] = []
    produced = tmp_path / "x.mp3"
    produced.write_bytes(b"x")

    def fake_extract(url: str, out, fmt: str, **kwargs: object) -> Extraction:
        seen.append(url)
        return Extraction(file=produced)

    monkeypatch.setattr(cli, "extract", fake_extract)

    assert cli.main(["--batch", str(links), "-q"]) == 0
    assert seen == [
        "https://www.bilibili.com/video/BV1saCezhEDj",
        "BV1xx411c7mD",
    ]


def test_queue_keeps_going_after_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    produced = tmp_path / "ok.mp3"
    produced.write_bytes(b"x")

    def fake_extract(url: str, out, fmt: str, **kwargs: object) -> Extraction:
        if "bad" in url:
            raise cli.ExtractError("unavailable", "boom")
        return Extraction(file=produced)

    monkeypatch.setattr(cli, "extract", fake_extract)

    assert cli.main(["BV1bad000001", "BV1saCezhEDj", "-q"]) == 3
    assert str(produced) in capsys.readouterr().out


def test_json_success(monkeypatch: pytest.MonkeyPatch, capsys, tmp_path: Path) -> None:
    file = tmp_path / "a.m4a"
    file.write_bytes(b"12345")
    monkeypatch.setattr(
        cli,
        "extract",
        lambda *a, **kw: Extraction(file=file, title="t", duration=1.0),
    )

    assert cli.main(["BV1xx411c7mD", "--json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "ok": True,
        "file": str(file),
        "bytes": 5,
        "skipped": False,
        "title": "t",
        "duration": 1.0,
    }


def test_bad_format_exits_two(tmp_path: Path) -> None:
    # argparse rejects unknown choices itself, which is still exit code 2.
    with pytest.raises(SystemExit) as caught:
        cli.main(["BV1xx411c7mD", "-f", "flac", "-o", str(tmp_path)])
    assert caught.value.code == 2


def test_error_code_maps_to_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def boom(*args: object, **kwargs: object) -> Extraction:
        raise ExtractError("auth-required", "需要登录")

    monkeypatch.setattr(cli, "extract", boom)

    assert cli.main(["BV1xx411c7mD"]) == 4
    assert "auth-required" in capsys.readouterr().err


def test_quiet_prints_only_the_path(
    monkeypatch: pytest.MonkeyPatch, capsys, tmp_path: Path
) -> None:
    file = tmp_path / "a.m4a"
    file.write_bytes(b"1")
    monkeypatch.setattr(cli, "extract", lambda *a, **kw: Extraction(file=file))

    assert cli.main(["-q", "BV1xx411c7mD"]) == 0
    assert capsys.readouterr().out.strip() == str(file)


def test_pretty_saved_card(tmp_path: Path) -> None:
    file = tmp_path / "a.mp3"
    file.write_bytes(b"x" * 2048)
    stream = io.StringIO()

    cli.Pretty(stream=stream).saved(Extraction(file=file, title="t", duration=70))

    out = stream.getvalue()
    assert "已保存" in out
    assert str(file) in out
    assert "1:10" in out


def test_pretty_failure_names_the_code() -> None:
    stream = io.StringIO()

    cli.Pretty(stream=stream).failure(ExtractError("auth-required", "需要登录"))

    out = stream.getvalue()
    assert "(auth-required)" in out
    assert "cookies" in out


def test_default_help_hides_advanced_options(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])

    out = capsys.readouterr().out
    assert "--json" not in out
    assert "--naming" not in out
    assert "--cookies" in out
    assert "--all" in out


def test_all_lists_every_option(capsys) -> None:
    assert cli.main(["--all"]) == 0

    out = capsys.readouterr().out
    assert "--json" in out
    assert "--naming" in out
    assert "--skip-existing" in out


def test_no_arguments_prints_a_welcome_screen(capsys) -> None:
    assert cli.main([]) == 0

    out = capsys.readouterr().out
    assert "bili-audio" in out
    assert "用法" in out
    assert "全部选项" in out
    # No machine-specific hints belong in the program's output.
    assert "桌面" not in out
