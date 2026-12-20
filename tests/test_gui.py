"""Tests for the window module that do not need a display.

Only pure helpers are covered here: constructing a ``tk.Tk()`` requires a
desktop, and CI runs headless most of the time.
"""

from __future__ import annotations

import sys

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
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj")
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


def test_video_format_switches_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    app = gui.App(root)
    assert "mp4" in app.format.cget("values")
    assert app.out_dir == gui.DEFAULT_OUT
    sep = "\\" if sys.platform == "win32" else "/"
    assert app.folder.cget("text") == f"桌面{sep}B站音频、视频"
    assert gui.DEFAULT_OUT.name == "B站音频、视频"

    app.format.set("mp4")
    app._on_format()
    assert "视频" in app.hint.cget("text")
    assert app.out_dir == gui.DEFAULT_OUT

    app.format.set("mp3")
    app._on_format()
    assert "mp3" in app.hint.cget("text")
    root.destroy()


def test_window_icon_is_attached_on_windows() -> None:
    """Tk 9 ignores iconphoto / iconbitmap(default=...) on a fresh window."""
    import ctypes
    import sys

    if sys.platform != "win32":
        pytest.skip("Windows-only check")
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    gui.App(root)
    root.update()
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
    big = ctypes.windll.user32.SendMessageW(hwnd, 0x7F, 1, 0)  # WM_GETICON, ICON_BIG
    small = ctypes.windll.user32.SendMessageW(hwnd, 0x7F, 0, 0)  # ICON_SMALL
    root.destroy()

    assert big and small


def test_queue_downloads_several_links(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    calls: list[str] = []
    files = []
    for index in range(2):
        produced = tmp_path / f"file{index}.mp3"
        produced.write_bytes(b"x" * 10)
        files.append(produced)

    def fake_extract(url: str, out, fmt: str, **kwargs: object):
        calls.append(url)
        return gui.Extraction(file=files[len(calls) - 1], title="t", duration=5.0)

    monkeypatch.setattr(gui, "extract", fake_extract)

    app = gui.App(root)
    app.out_dir = tmp_path
    app.entry.delete("1.0", "end")
    app.entry.insert(
        "1.0", "BV1saCezhEDj\nhttps://www.bilibili.com/video/BV1xx411c7mD"
    )
    app.start()
    for _ in range(200):
        root.update()
        if not app.running:
            break
        root.after(10)
        root.update()
    root.update()

    assert calls == ["BV1saCezhEDj", "https://www.bilibili.com/video/BV1xx411c7mD"]
    assert "全部完成 · 2 个" in app.status.cget("text")
    assert app.open_file.winfo_manager() == "pack"
    root.destroy()


def test_queue_keeps_going_after_one_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    calls: list[str] = []
    produced = tmp_path / "good.mp3"
    produced.write_bytes(b"x" * 10)

    def fake_extract(url: str, out, fmt: str, **kwargs: object):
        calls.append(url)
        if "bad" in url:
            raise gui.ExtractError("unavailable", "boom")
        return gui.Extraction(file=produced, title="t", duration=5.0)

    monkeypatch.setattr(gui, "extract", fake_extract)

    app = gui.App(root)
    app.out_dir = tmp_path
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj\nBV1bad000001")
    app.start()
    for _ in range(200):
        root.update()
        if not app.running:
            break
        root.after(10)
        root.update()
    root.update()

    assert len(calls) == 2
    assert "完成 1 个 · 失败 1 个" in app.status.cget("text")
    assert app.open_file.winfo_manager() == "pack"
    root.destroy()


def test_account_choices_map_to_cookie_options() -> None:
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")

    app = gui.App(root)
    assert list(app.account.cget("values")) == [
        "不登录",
        "Edge",
        "Chrome",
        "Firefox",
        "cookies.txt",
    ]

    app.account.set("Edge")
    assert app._account_kwargs() == {"cookies_from_browser": "edge"}
    app.account.set("Chrome")
    assert app._account_kwargs() == {"cookies_from_browser": "chrome"}
    app.account.set("cookies.txt")
    app._cookies_file = "C:/tmp/cookies.txt"
    assert app._account_kwargs() == {"cookies": "C:/tmp/cookies.txt"}
    app.account.set("不登录")
    assert app._account_kwargs() == {}
    root.destroy()
