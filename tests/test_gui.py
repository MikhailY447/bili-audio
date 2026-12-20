"""Tests for the window module.

Each test needs a Tk display; on a machine without one they are skipped.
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


def _pump(root, condition, rounds: int = 400) -> bool:
    for _ in range(rounds):
        root.update()
        if condition():
            return True
        root.after(5)
        root.update()
    return condition()


def _new_app():
    tkinter = pytest.importorskip("tkinter")
    try:
        root = tkinter.Tk()
    except tkinter.TclError:
        pytest.skip("no display available")
    return root, gui.App(root)


def test_parse_then_download_single(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    produced = tmp_path / "测试视频 [BV1saCezhEDj].mp3"
    produced.write_bytes(b"x" * 2048)
    seen: dict = {}

    def fake_list_entries(url, **kwargs):
        return [gui.Entry(url="BV1saCezhEDj", title="测试视频", duration=70.0)]

    def fake_extract(url, out, fmt, **kwargs):
        seen.update(url=url, out=out, fmt=fmt)
        kwargs["hook"]({"status": "downloading", "total_bytes": 100, "downloaded_bytes": 50})
        return gui.Extraction(file=produced, title="测试视频", duration=70.0)

    monkeypatch.setattr(gui, "list_entries", fake_list_entries)
    monkeypatch.setattr(gui, "extract", fake_extract)

    root, app = _new_app()
    app.out_dir = tmp_path
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj")

    app.parse()
    assert _pump(root, lambda: not app.parsing)
    assert len(app.entries) == 1
    assert app.checked == {0}
    assert app.count.cget("text") == "已选 1 / 1"

    app.start()
    assert _pump(root, lambda: not app.running)
    root.update()

    assert seen == {"url": "BV1saCezhEDj", "out": tmp_path, "fmt": "mp3"}
    assert "完成" in app.status.cget("text")
    assert app.tree.item("0", "values")[3] == "完成"
    assert app.open_folder.winfo_manager() == "pack"
    root.destroy()


def test_parse_several_items_starts_unchecked(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    def fake_list_entries(url, **kwargs):
        return [
            gui.Entry(url="BV1saCezhEDj", title="第一个视频", duration=10.0),
            gui.Entry(url="BV1xx411c7mD", title="第二个视频", duration=20.0),
        ]

    monkeypatch.setattr(gui, "list_entries", fake_list_entries)
    root, app = _new_app()
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj")

    app.parse()
    assert _pump(root, lambda: not app.parsing)
    root.update()

    assert len(app.entries) == 2
    assert app.checked == set()
    assert app.count.cget("text") == "已选 0 / 2"
    assert str(app.action.cget("state")) == "disabled"

    app._select("all")
    assert app.checked == {0, 1}
    app._select("invert")
    assert app.checked == set()
    app._select("all")
    app._select("none")
    assert app.checked == set()

    app._toggle(0)
    assert app.checked == {0}

    app.search_var.set("第二个")
    root.update()
    assert app.tree.get_children() == ("1",)
    app._select("all")
    assert app.checked == {0, 1}
    root.destroy()


def test_parse_error_shows_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_list_entries(url, **kwargs):
        raise gui.ExtractError("unavailable", "boom")

    monkeypatch.setattr(gui, "list_entries", fake_list_entries)
    root, app = _new_app()
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj")

    app.parse()
    assert _pump(root, lambda: not app.parsing)
    root.update()

    assert app.entries == []
    assert "放不出来" in app.status.cget("text")
    assert str(app.parse_button.cget("state")) == "normal"
    root.destroy()


def test_queue_downloads_selected_items(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    calls: list[str] = []
    files: dict[str, object] = {}

    def fake_list_entries(url, **kwargs):
        return [
            gui.Entry(url="BV1saCezhEDj", title="第一个", duration=5.0),
            gui.Entry(url="BV1xx411c7mD", title="第二个", duration=6.0),
        ]

    def fake_extract(url, out, fmt, **kwargs):
        calls.append(url)
        produced = tmp_path / f"{len(calls)}.mp3"
        produced.write_bytes(b"x" * 10)
        files[url] = produced
        return gui.Extraction(file=produced, title="t", duration=5.0)

    monkeypatch.setattr(gui, "list_entries", fake_list_entries)
    monkeypatch.setattr(gui, "extract", fake_extract)

    root, app = _new_app()
    app.out_dir = tmp_path
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj\nBV1xx411c7mD")
    app.parse()
    assert _pump(root, lambda: not app.parsing)
    app._select("all")

    app.start()
    assert _pump(root, lambda: not app.running)
    root.update()

    assert calls == ["BV1saCezhEDj", "BV1xx411c7mD"]
    assert "全部完成 · 2 个" in app.status.cget("text")
    assert app.tree.item("0", "values")[3] == "完成"
    assert app.tree.item("1", "values")[3] == "完成"
    root.destroy()


def test_queue_keeps_going_after_one_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    calls: list[str] = []

    def fake_list_entries(url, **kwargs):
        return [
            gui.Entry(url="BV1saCezhEDj", title="好视频", duration=5.0),
            gui.Entry(url="BV1bad000001", title="坏视频", duration=6.0),
        ]

    produced = tmp_path / "good.mp3"
    produced.write_bytes(b"x" * 10)

    def fake_extract(url, out, fmt, **kwargs):
        calls.append(url)
        if "bad" in url:
            raise gui.ExtractError("unavailable", "boom")
        return gui.Extraction(file=produced, title="t", duration=5.0)

    monkeypatch.setattr(gui, "list_entries", fake_list_entries)
    monkeypatch.setattr(gui, "extract", fake_extract)

    root, app = _new_app()
    app.out_dir = tmp_path
    app.entry.delete("1.0", "end")
    app.entry.insert("1.0", "BV1saCezhEDj\nBV1bad000001")
    app.parse()
    assert _pump(root, lambda: not app.parsing)
    app._select("all")

    app.start()
    assert _pump(root, lambda: not app.running)
    root.update()

    assert calls == ["BV1saCezhEDj", "BV1bad000001"]
    assert "完成 1 个 · 失败 1 个" in app.status.cget("text")
    assert app.tree.item("0", "values")[3] == "完成"
    assert app.tree.item("1", "values")[3] == "失败"
    assert app.open_file.winfo_manager() == "pack"
    root.destroy()


def test_video_format_switches_hint() -> None:
    root, app = _new_app()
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


def test_account_choices_map_to_cookie_options() -> None:
    root, app = _new_app()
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
