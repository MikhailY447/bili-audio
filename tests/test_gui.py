"""Tests for the window module that do not need a display.

Only pure helpers are covered here: constructing a ``tk.Tk()`` requires a
desktop, and CI runs headless most of the time.
"""

from __future__ import annotations

import pytest

pytest.importorskip("tkinter")

import bili_audio.cli as cli  # noqa: E402
import bili_audio.gui as gui  # noqa: E402


@pytest.mark.parametrize(
    ("clipboard", "expected"),
    [
        ("https://www.bilibili.com/video/BV1saCezhEDj/", "https://www.bilibili.com/video/BV1saCezhEDj/"),
        ("https://b23.tv/AbCdEf", "https://b23.tv/AbCdEf"),
        ("BV1saCezhEDj", "BV1saCezhEDj"),
        ("av170001", "av170001"),
        # The share button copies "title + link" on one line.
        ("【猫猫】 https://b23.tv/AbCdEf", "https://b23.tv/AbCdEf"),
        # Trailing Chinese punctuation is part of the sentence, not the URL.
        ("看这个 https://www.bilibili.com/video/BV1saCezhEDj/，笑死", "https://www.bilibili.com/video/BV1saCezhEDj/"),
        ("随手写的一句话", ""),
        ("", ""),
        ("   ", ""),
        ("https://www.youtube.com/watch?v=abc", ""),
    ],
)
def test_pick_link(clipboard: str, expected: str) -> None:
    assert gui.pick_link(clipboard) == expected


def test_pick_link_ignores_giant_text() -> None:
    assert gui.pick_link("https://b23.tv/AbCdEf" + "x" * 600) == ""


def test_window_hints_cover_every_error_code() -> None:
    assert set(gui.HINTS) == set(cli.EXIT_CODES)


def test_ellipsis_keeps_short_text() -> None:
    assert gui._ellipsis("短标题", 10) == "短标题"
    assert gui._ellipsis("一" * 20, 10) == "一" * 9 + "…"


def test_window_download_flow(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Drive the real window once: click, thread, queue, result row."""
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    produced = tmp_path / "我剪了个指甲 [BV1saCezhEDj].mp3"
    produced.write_bytes(b"x" * 2048)
    seen: dict = {}

    def fake_extract(url, out, fmt, **kwargs):
        seen.update(url=url, out=out, fmt=fmt)
        kwargs["hook"]({"status": "downloading", "total_bytes": 100, "downloaded_bytes": 50})
        return gui.Extraction(file=produced, title="t", duration=70.0)

    monkeypatch.setattr(gui, "extract", fake_extract)

    app = gui.App(root)
    app.out_dir = tmp_path
    app.format.set("mp3")
    app.entry.delete(0, "end")
    app.entry.insert(0, "BV1saCezhEDj")
    app.start()
    for _ in range(200):
        root.update()
        if not app.running:
            break
        root.after(10)
        root.update()
    root.update()

    assert app.running is False
    assert seen == {"url": "BV1saCezhEDj", "out": tmp_path, "fmt": "mp3"}
    assert "完成" in app.status.cget("text")
    assert app.open_folder.winfo_manager() == "pack"
    root.destroy()


def test_video_format_switches_hint_and_default_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    app = gui.App(root)
    assert "mp4" in app.format.cget("values")

    app.format.set("mp4")
    app._on_format()
    assert app.out_dir == gui.VIDEO_OUT
    assert "视频" in app.hint.cget("text")
    assert app.folder.cget("text") == "桌面\\B站视频"

    # A folder the user picked by hand must not be swapped for mp3 again.
    app.out_dir = tmp_path
    app._picked_folder = True
    app.format.set("mp3")
    app._on_format()
    assert app.out_dir == tmp_path
    assert "mp3" in app.hint.cget("text")
    root.destroy()
