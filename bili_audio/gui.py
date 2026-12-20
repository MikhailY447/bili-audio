"""A small window around :mod:`bili_audio.core`.

The command line is still the full-featured interface; this module exists
because double-clicking a desktop icon should open a window, not a console.
It reads the link from the clipboard when one is there, so the usage stays
"copy the link, double-click, press download".

Only details that the CLI already supports are exposed here: one URL, one
format, one folder. Everything else stays on the command line.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import pathlib
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from .core import Extraction, extract, find_links
from .errors import ExtractError
from .style import human_bytes, human_duration, human_speed

APP_ID = "bili-video-audio"
TITLE = "B站视频/音频提取"
# Windows 文件名不允许 «/»，桌面上用一个文件夹装音频和视频。
DEFAULT_OUT = pathlib.Path.home() / "Desktop" / "B站音频、视频"

# Sizes are written in 96-dpi pixels and scaled by the display, so the window
# looks the same on a 100% and a 150% screen.
WIDTH = 620
MIN_WIDTH = 560

ACCENT = "#FB7299"  # Bilibili pink
ACCENT_DARK = "#E45C82"
BG = "#FFF9FB"
PANEL = "#FFFFFF"
INK = "#18191C"
MUTED = "#8A8F99"
LINE = "#F2E2E7"
TROUGH = "#FFEDF2"
OK = "#1A9E5F"
ERROR = "#D9385B"

FONT_FAMILY = "Microsoft YaHei UI"
FONT_TITLE = (FONT_FAMILY, 17, "bold")
FONT_SUB = (FONT_FAMILY, 10)
FONT_LABEL = (FONT_FAMILY, 10)
FONT_BOLD = (FONT_FAMILY, 10, "bold")
FONT_INPUT = (FONT_FAMILY, 11)
FONT_BUTTON = (FONT_FAMILY, 11, "bold")

ACCOUNTS = ["不登录", "Edge", "Chrome", "Firefox", "cookies.txt"]

# Same idea as the CLI hints, but written for someone looking at a window.
HINTS = {
    "bad-format": "格式不支持，换一个格式再试。",
    "bad-input": "这个链接看不懂，回 B 站重新复制一次。",
    "unavailable": "这个视频放不出来：可能已删除、有地区限制，或者稿件不可见。",
    "auth-required": "这个视频要登录或购买。先用右上角「账号」选浏览器登录。",
    "rate-limited": "请求太快被 B 站限流了，等几分钟再试。",
    "network": "网络连不上，检查一下网络再点一次。",
    "missing-output": "下载完了却没找到文件，换个保存位置试试。",
    "unknown": "出错了，可以再试一次。",
}


def pick_link(text: str) -> str:
    """Return the link inside clipboard text, or ``""`` when there is none.

    Bilibili's share button copies a title *and* a link on the same line, so
    pulling the URL out beats returning the whole line.
    """
    value = (text or "").strip()
    if not value or len(value) > 500:
        return ""
    links = find_links(value)
    return links[0] if links else ""


def _ellipsis(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _settings_path() -> pathlib.Path:
    if os.name == "nt":
        base = pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home())
        return base / "bili-audio" / "settings.json"
    if sys.platform == "darwin":
        return (
            pathlib.Path.home() / "Library" / "Application Support" / "bili-audio" / "settings.json"
        )
    return pathlib.Path.home() / ".config" / "bili-audio" / "settings.json"


def _read_settings() -> dict:
    try:
        return json.loads(_settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_settings(data: dict) -> None:
    with contextlib.suppress(OSError):
        path = _settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _asset(name: str) -> pathlib.Path | None:
    path = pathlib.Path(__file__).with_name("assets") / name
    return path if path.exists() else None


def _open_path(target: pathlib.Path) -> None:
    """Open a file or folder with the platform's file manager."""
    if os.name == "nt":
        os.startfile(str(target))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


def _apply_font_family(root: tk.Tk) -> None:
    """Pick a CJK font the running system actually has."""
    global FONT_FAMILY, FONT_TITLE, FONT_SUB, FONT_LABEL, FONT_BOLD, FONT_INPUT, FONT_BUTTON
    if os.name == "nt":
        candidates = ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI")
    elif sys.platform == "darwin":
        candidates = ("PingFang SC", "Hiragino Sans GB", "STHeiti", "Helvetica Neue", "Arial")
    else:
        candidates = ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "Noto Sans", "DejaVu Sans")
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()
    family = next((name for name in candidates if name in available), None)
    if family is None:
        with contextlib.suppress(tk.TclError):
            family = tkfont.nametofont("TkDefaultFont").actual("family")
    FONT_FAMILY = family or candidates[-1]
    FONT_TITLE = (FONT_FAMILY, 17, "bold")
    FONT_SUB = (FONT_FAMILY, 10)
    FONT_LABEL = (FONT_FAMILY, 10)
    FONT_BOLD = (FONT_FAMILY, 10, "bold")
    FONT_INPUT = (FONT_FAMILY, 11)
    FONT_BUTTON = (FONT_FAMILY, 11, "bold")


def _prepare_process() -> None:
    """Make the taskbar show our icon and the text stay sharp."""
    with contextlib.suppress(Exception):
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    with contextlib.suppress(Exception):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    with contextlib.suppress(Exception):
        ctypes.windll.user32.SetProcessDPIAware()


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: queue.Queue = queue.Queue()
        self.running = False
        self.out_dir = DEFAULT_OUT
        self.result: Extraction | None = None
        self._indeterminate = False
        self._title: str | None = None
        self._fmt = "mp3"
        self._total = 1
        self._index = 0
        self._ok = 0
        self._failures: list[ExtractError] = []
        self._settings = _read_settings()
        self._cookies_file = self._settings.get("cookies") or None
        self._account_prev = "不登录"

        root.title(TITLE)
        root.configure(bg=BG)
        root.resizable(True, True)
        self._set_icon(root)
        _apply_font_family(root)
        self._build()
        self._prefill()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._fit()
        self._center()
        root.after(80, self._pump)

    # -- construction ---------------------------------------------------

    def _set_icon(self, root: tk.Tk) -> None:
        # On Windows only `iconbitmap(<file>)` sets the icon of *this* window
        # (title bar + taskbar). The `default=` variant only covers windows
        # created later, and `iconphoto` is a no-op on a fresh Tk 9 window, so
        # both of those left the Tk feather showing.
        ico = _asset("icon.ico")
        if ico is not None and os.name == "nt":
            with contextlib.suppress(tk.TclError):
                root.iconbitmap(str(ico))
            with contextlib.suppress(tk.TclError):
                root.iconbitmap(default=str(ico))
            return
        png = _asset("icon-256.png")
        if png is not None:
            with contextlib.suppress(tk.TclError):
                self._window_icon = tk.PhotoImage(file=str(png))
                root.iconphoto(True, self._window_icon)

    def _build(self) -> None:
        wrap = tk.Frame(self.root, bg=BG)
        wrap.pack(fill="both", expand=True, padx=28, pady=(24, 18))

        tk.Label(wrap, text=TITLE, bg=BG, fg=INK, font=FONT_TITLE).pack(anchor="w")
        self.hint = tk.Label(
            wrap,
            text="粘贴 B 站视频链接，声音存成 mp3",
            bg=BG,
            fg=MUTED,
            font=FONT_SUB,
        )
        self.hint.pack(anchor="w", pady=(4, 0))

        label_row = tk.Frame(wrap, bg=BG)
        label_row.pack(fill="x", pady=(22, 8))
        tk.Label(label_row, text="视频链接", bg=BG, fg=INK, font=FONT_BOLD).pack(side="left")
        self.count = tk.Label(
            label_row, text="每行一个，可粘贴多个", bg=BG, fg=MUTED, font=FONT_LABEL
        )
        self.count.pack(side="right")

        box = tk.Frame(wrap, bg=BG)
        box.pack(fill="both", expand=True)
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.entry = tk.Text(
            box,
            font=FONT_INPUT,
            bg=PANEL,
            fg=INK,
            relief="flat",
            height=3,
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
            insertbackground=INK,
            padx=10,
            pady=8,
        )
        self.entry.grid(row=0, column=0, sticky="nsew")
        self.entry_scroll = ttk.Scrollbar(box, orient="vertical", command=self.entry.yview)
        self.entry.configure(yscrollcommand=self._on_text_scroll)
        self.entry.bind("<<Modified>>", self._on_input_changed)
        for sequence in ("<Control-Return>", "<Command-Return>"):
            self.entry.bind(sequence, lambda _event: (self.start(), "break")[1])

        options = tk.Frame(wrap, bg=BG)
        options.pack(fill="x", pady=(14, 0))

        tk.Label(options, text="保存到", bg=BG, fg=MUTED, font=FONT_LABEL).pack(side="left")
        self.folder = tk.Button(
            options,
            text="",
            command=self._pick_folder,
            font=FONT_LABEL,
            bg=BG,
            fg=ACCENT,
            activebackground=BG,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=4,
            pady=0,
        )
        self.folder.pack(side="left")
        self._refresh_folder()

        self.format = ttk.Combobox(
            options, values=["mp3", "m4a", "mp4"], width=5, state="readonly", font=FONT_LABEL
        )
        self.format.set("mp3")
        self.format.bind("<<ComboboxSelected>>", self._on_format)
        self.account = ttk.Combobox(
            options, values=ACCOUNTS, width=10, state="readonly", font=FONT_LABEL
        )
        saved = str(self._settings.get("account") or "不登录")
        missing_cookie_file = not (
            self._cookies_file and pathlib.Path(self._cookies_file).exists()
        )
        if saved == "cookies.txt" and missing_cookie_file:
            saved = "不登录"
        self.account.set(saved if saved in ACCOUNTS else "不登录")
        self._account_prev = self.account.get()
        self.account.bind("<<ComboboxSelected>>", self._on_account)
        # Packed right-to-left: account, format.
        self.account.pack(side="right")
        tk.Label(options, text="账号", bg=BG, fg=MUTED, font=FONT_LABEL).pack(
            side="right", padx=(18, 8)
        )
        self.format.pack(side="right")
        tk.Label(options, text="格式", bg=BG, fg=MUTED, font=FONT_LABEL).pack(
            side="right", padx=(0, 8)
        )

        self.action = tk.Button(
            wrap,
            text="下载",
            command=self.start,
            font=FONT_BUTTON,
            bg=ACCENT,
            fg="#FFFFFF",
            activebackground=ACCENT_DARK,
            activeforeground="#FFFFFF",
            disabledforeground="#FFD9E4",
            relief="flat",
            bd=0,
            cursor="hand2",
            pady=11,
        )
        self.action.pack(fill="x", pady=(18, 0))

        style = ttk.Style(self.root)
        with contextlib.suppress(tk.TclError):
            style.theme_use("vista")
        style.configure(
            "Slim.Horizontal.TProgressbar",
            troughcolor=TROUGH,
            background=ACCENT,
            bordercolor=TROUGH,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=8,
        )
        self.progress = ttk.Progressbar(
            wrap, mode="determinate", maximum=100, style="Slim.Horizontal.TProgressbar"
        )
        self.progress.pack(fill="x", pady=(18, 0))

        # Status text keeps the left side; the two result links appear on the
        # right once there is a file, so nothing has to be reserved up front.
        status_row = tk.Frame(wrap, bg=BG)
        status_row.pack(fill="x", pady=(10, 0))
        self.status = tk.Label(
            status_row, text="把链接粘到上面，然后点「下载」", bg=BG, fg=MUTED, font=FONT_LABEL
        )
        self.status.pack(side="left")
        self.open_file = self._flat_button(status_row, "打开文件", self._open_file)
        self.open_folder = self._flat_button(status_row, "打开文件夹", self._open_folder)

    def _flat_button(self, parent: tk.Misc, text: str, command) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=FONT_LABEL,
            bg=BG,
            fg=ACCENT,
            activebackground=BG,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=0,
            pady=0,
        )

    def _scaled(self, pixels: int) -> int:
        """Turn a 96-dpi size into real pixels for this display scaling."""
        return round(pixels * self.root.winfo_fpixels("1p") / (96 / 72))

    def _fit(self) -> None:
        """Start at WIDTH with the natural height, plus room for the result links."""
        self.root.update_idletasks()
        height = self.root.winfo_reqheight() + self._scaled(8)
        self.root.geometry(f"{self._scaled(WIDTH)}x{height}")
        self.root.minsize(self._scaled(MIN_WIDTH), height)

    def _center(self) -> None:
        """Move the window to the middle of the screen, keeping its size."""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = max((self.root.winfo_screenwidth() - width) // 2, 0)
        y = max((self.root.winfo_screenheight() - height) // 3, 0)
        self.root.geometry(f"+{x}+{y}")

    def _prefill(self) -> None:
        try:
            links = find_links(self.root.clipboard_get())
        except Exception:
            links = []
        if links:
            self.entry.insert("1.0", "\n".join(links))
        self.entry.mark_set("insert", "end")
        self.entry.focus_set()

    def _on_input_changed(self, _event=None) -> None:
        if not self.entry.edit_modified():
            return
        self.entry.edit_modified(False)
        links = find_links(self.entry.get("1.0", "end"))
        self.count.configure(
            text=f"已识别 {len(links)} 个链接" if links else "每行一个，可粘贴多个"
        )

    def _on_text_scroll(self, first: str, last: str) -> None:
        self.entry_scroll.set(first, last)
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.entry_scroll.grid_remove()
        else:
            self.entry_scroll.grid(row=0, column=1, sticky="ns")

    # -- small actions --------------------------------------------------

    def _refresh_folder(self) -> None:
        desktop = "桌面\\B站音频、视频" if os.name == "nt" else "桌面/B站音频、视频"
        shown = (
            desktop
            if self.out_dir == DEFAULT_OUT
            else _ellipsis(str(self.out_dir), 46)
        )
        self.folder.configure(text=shown)

    def _pick_folder(self) -> None:
        chosen = filedialog.askdirectory(parent=self.root, title="选择保存位置")
        if chosen:
            self.out_dir = pathlib.Path(chosen)
            self._refresh_folder()

    def _on_format(self, _event=None) -> None:
        self._refresh_hint()

    def _on_account(self, _event=None) -> None:
        value = self.account.get()
        if value == "cookies.txt":
            chosen = filedialog.askopenfilename(
                parent=self.root,
                title="选择 cookies.txt",
                filetypes=[("cookies.txt", "*.txt"), ("所有文件", "*.*")],
            )
            if not chosen:
                self.account.set(self._account_prev)
                return
            self._cookies_file = chosen
        self._account_prev = value
        _write_settings({"account": value, "cookies": self._cookies_file or ""})

    def _account_kwargs(self) -> dict:
        value = self.account.get()
        if value in ("Edge", "Chrome", "Firefox"):
            return {"cookies_from_browser": value.lower()}
        if value == "cookies.txt" and self._cookies_file:
            return {"cookies": self._cookies_file}
        return {}

    def _refresh_hint(self) -> None:
        text = {
            "mp3": "粘贴 B 站视频链接，声音存成 mp3",
            "m4a": "粘贴 B 站视频链接，声音存成 m4a（原始音质）",
            "mp4": "粘贴 B 站视频链接，整段视频存成 mp4",
        }.get(self.format.get(), "粘贴 B 站视频链接")
        self.hint.configure(text=text)

    def _open_file(self) -> None:
        if self.result and self.result.file.exists():
            _open_path(self.result.file)
        else:
            self._say("文件不见了，可能被移动或删除。", MUTED)

    def _open_folder(self) -> None:
        target = self.result.file.parent if self.result else self.out_dir
        if target.exists():
            _open_path(target)
        else:
            self._say("文件夹还不存在，下载一个文件之后就有啦。", MUTED)

    def _say(self, text: str, color: str = MUTED) -> None:
        self.status.configure(text=text, fg=color)

    # -- the download ---------------------------------------------------

    def _with_prefix(self, text: str) -> str:
        if self._total > 1:
            return f"第 {self._index}/{self._total} 个 · {text}"
        return text

    def start(self) -> None:
        if self.running:
            return
        value = self.entry.get("1.0", "end").strip()
        links = find_links(value)
        if not links and value:
            links = [value]
        if not links:
            self._say("先把 B 站视频链接粘到上面。", ERROR)
            self.entry.focus_set()
            return

        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._say("这个文件夹没法写入，换一个保存位置。", ERROR)
            return

        self.running = True
        self._title = None
        self._fmt = self.format.get()
        self._total = len(links)
        self._index = 0
        self._ok = 0
        self._failures = []
        self.action.configure(state="disabled", text="正在下载…")
        self.open_file.pack_forget()
        self.open_folder.pack_forget()
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(14)
        self._indeterminate = True
        self._say("正在准备队列…" if self._total > 1 else "正在解析链接…")

        extra = self._account_kwargs()
        threading.Thread(target=self._work, args=(links, self._fmt, extra), daemon=True).start()

    def _work(self, urls: list[str], fmt: str, extra: dict) -> None:
        for index, url in enumerate(urls, 1):
            self.events.put(("item", (index, url)))

            def hook(info: dict) -> None:
                self.events.put(("hook", info))

            try:
                result = extract(url, self.out_dir, fmt, hook=hook, **extra)
            except ExtractError as exc:
                self.events.put(("failed", (index, url, exc)))
            except Exception as exc:  # noqa: BLE001 - a window must not die on a surprise
                self.events.put(("failed", (index, url, ExtractError("unknown", str(exc)))))
            else:
                self.events.put(("done", (index, result)))
        self.events.put(("finished", None))

    def _pump(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "hook":
                    self._on_hook(payload)
                elif kind == "item":
                    self._on_item(*payload)
                elif kind == "done":
                    self._on_done(*payload)
                elif kind == "failed":
                    self._on_failed(*payload)
                elif kind == "finished":
                    self._on_finished()
        except queue.Empty:
            pass
        self.root.after(80, self._pump)

    def _on_item(self, index: int, url: str) -> None:
        self._index = index
        self._title = None
        self._determinate()
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(14)
        self._indeterminate = True
        self._say(self._with_prefix("正在解析链接…"))

    def _on_hook(self, info: dict) -> None:
        title = (info.get("info_dict") or {}).get("title") or info.get("title")
        if title and title != self._title:
            self._title = title
            self._say(self._with_prefix(_ellipsis(title, 52)), INK)

        status = info.get("status")

        if info.get("postprocessor"):
            if status == "started":
                self._finish_bar()
                action = "合并音视频" if self._fmt == "mp4" else f"转成 {self._fmt}"
                self._say(self._with_prefix(f"下载完成，正在{action}…"))
            return

        if status == "downloading":
            total = info.get("total_bytes") or info.get("total_bytes_estimate") or 0
            done = info.get("downloaded_bytes") or 0
            if total:
                fraction = min(done / total, 1.0)
                self._determinate()
                self.progress["value"] = fraction * 100
                self._say(
                    self._with_prefix(f"{fraction * 100:.0f}%   {human_speed(info.get('speed'))}")
                )
            return

        if status == "finished":
            self._say(self._with_prefix("下载完成，正在处理…"))

    def _determinate(self) -> None:
        if self._indeterminate:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)
            self._indeterminate = False

    def _finish_bar(self) -> None:
        self._determinate()
        self.progress["value"] = 100

    def _on_done(self, index: int, result: Extraction) -> None:
        self._ok += 1
        self.result = result
        self._finish_bar()
        if self._total == 1:
            self.action.configure(state="normal", text="下载")
            if result.skipped:
                self._say(f"已经下过了：{_ellipsis(result.file.name, 44)}", INK)
            else:
                size = human_bytes(result.size)
                length = human_duration(result.duration)
                self._say(
                    f"完成 · {size} · {length} · {_ellipsis(result.file.name, 38)}", OK
                )
            self.open_folder.pack(side="right")
            self.open_file.pack(side="right", padx=(0, 18))
        else:
            self._say(self._with_prefix("已保存"))

    def _on_failed(self, index: int, url: str, exc: ExtractError) -> None:
        self._failures.append(exc)
        self._determinate()
        self.progress["value"] = 0
        hint = HINTS.get(exc.code, HINTS["unknown"])
        if exc.code == "unknown" and exc.args:
            hint = f"{hint}（{_ellipsis(str(exc.args[0]), 60)}）"
        if self._total == 1:
            self.action.configure(state="normal", text="下载")
            self._say(hint, ERROR)
        else:
            self._say(self._with_prefix(hint), ERROR)

    def _on_finished(self) -> None:
        self.running = False
        self.action.configure(state="normal", text="下载")
        if self._total == 1:
            return
        failed = len(self._failures)
        if failed:
            hint = HINTS.get(self._failures[-1].code, HINTS["unknown"])
            self._say(f"完成 {self._ok} 个 · 失败 {failed} 个：{_ellipsis(hint, 16)}", ERROR)
        else:
            self._say(f"全部完成 · {self._ok} 个", OK)
        if self.result is not None:
            self.open_folder.pack(side="right")
            self.open_file.pack(side="right", padx=(0, 18))

    def _on_close(self) -> None:
        if self.running:
            from tkinter import messagebox

            if not messagebox.askokcancel(TITLE, "还在下载，关掉窗口会中断。确定要关吗？"):
                return
        self.root.destroy()


def main(argv: list[str] | None = None) -> int:
    del argv  # the window takes its input from the clipboard, not from a shell
    _prepare_process()
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - needs a broken Tk install
        if sys.stderr is not None:
            print(f"cannot open a window: {exc}", file=sys.stderr)
        return 1
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
