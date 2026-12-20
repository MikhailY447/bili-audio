"""A small window around :mod:`bili_audio.core`.

Paste one or more links, press 解析 to get the list of videos behind them
(all parts of a multi-P video, all episodes of a collection, or just one
row for a plain video), tick the ones you want and press 下载选中.

Only details that the CLI already supports are exposed here. Everything
else stays on the command line.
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

from .core import Entry, Extraction, extract, find_links, list_entries
from .errors import ExtractError
from .style import human_bytes, human_duration, human_speed

APP_ID = "bili-video-audio"
TITLE = "B站视频/音频提取"
# Windows 文件名不允许 «/»，桌面上用一个文件夹装音频和视频。
DEFAULT_OUT = pathlib.Path.home() / "Desktop" / "B站音频、视频"

# Sizes are written in 96-dpi pixels and scaled by the display, so the window
# looks the same on a 100% and a 150% screen.
WIDTH = 760
MIN_WIDTH = 620

ACCENT = "#FB7299"  # Bilibili pink
ACCENT_DARK = "#E45C82"
PINK_SOFT = "#FFE8F0"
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
CHECKED = "☑"
UNCHECKED = "☐"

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
        self.parsing = False
        self.entries: list[Entry] = []
        self.statuses: list[str] = []
        self.checked: set[int] = set()
        self.out_dir = DEFAULT_OUT
        self.result: Extraction | None = None
        self._indeterminate = False
        self._title: str | None = None
        self._fmt = "mp3"
        self._total = 0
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
        wrap.pack(fill="both", expand=True, padx=24, pady=(18, 14))

        tk.Label(wrap, text=TITLE, bg=BG, fg=INK, font=FONT_TITLE).pack(anchor="w")
        self.hint = tk.Label(
            wrap, text="粘贴链接 → 解析 → 勾选 → 下载", bg=BG, fg=MUTED, font=FONT_SUB
        )
        self.hint.pack(anchor="w", pady=(2, 0))

        # --- link input ----------------------------------------------------
        label_row = tk.Frame(wrap, bg=BG)
        label_row.pack(fill="x", pady=(16, 6))
        tk.Label(label_row, text="视频链接", bg=BG, fg=INK, font=FONT_BOLD).pack(side="left")
        tk.Label(
            label_row,
            text="支持 BV 号 / 多 P / 合集",
            bg=BG,
            fg=MUTED,
            font=FONT_LABEL,
        ).pack(side="right")

        url_row = tk.Frame(wrap, bg=BG)
        url_row.pack(fill="x")
        self.parse_button = tk.Button(
            url_row,
            text="解析",
            command=self.parse,
            font=FONT_BOLD,
            bg=PINK_SOFT,
            fg=ACCENT_DARK,
            activebackground="#FFD9E4",
            activeforeground=ACCENT_DARK,
            disabledforeground="#E8B6C6",
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=18,
            pady=8,
        )
        self.parse_button.pack(side="right", padx=(8, 0))
        self.entry = tk.Text(
            url_row,
            font=FONT_INPUT,
            bg=PANEL,
            fg=INK,
            relief="flat",
            height=2,
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
            insertbackground=INK,
            padx=8,
            pady=6,
        )
        self.entry.pack(side="left", fill="x", expand=True)
        for sequence in ("<Control-Return>", "<Command-Return>"):
            self.entry.bind(sequence, lambda _event: (self.parse(), "break")[1])

        # --- list ----------------------------------------------------------
        list_head = tk.Frame(wrap, bg=BG)
        list_head.pack(fill="x", pady=(16, 6))
        tk.Label(list_head, text="视频列表", bg=BG, fg=INK, font=FONT_BOLD).pack(side="left")
        search_frame = tk.Frame(list_head, bg=BG)
        search_frame.pack(side="right")
        tk.Label(search_frame, text="搜索", bg=BG, fg=MUTED, font=FONT_LABEL).pack(
            side="left", padx=(0, 4)
        )
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_tree())
        self.search = tk.Entry(
            search_frame,
            textvariable=self.search_var,
            width=16,
            font=FONT_LABEL,
            bg=PANEL,
            fg=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
            insertbackground=INK,
        )
        self.search.pack(side="left", ipady=3)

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
        style.configure(
            "List.Treeview",
            font=FONT_LABEL,
            rowheight=self._scaled(28),
            background=PANEL,
            fieldbackground=PANEL,
            foreground=INK,
        )
        style.configure("List.Treeview.Heading", font=FONT_BOLD)

        table = tk.Frame(wrap, bg=BG)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(
            table,
            columns=("check", "title", "duration", "status"),
            show="headings",
            selectmode="none",
            height=5,
            style="List.Treeview",
        )
        self.tree.heading("check", text="选")
        self.tree.heading("title", text="标题", anchor="w")
        self.tree.heading("duration", text="时长")
        self.tree.heading("status", text="状态")
        self.tree.column(
            "check",
            width=self._scaled(44),
            minwidth=self._scaled(44),
            anchor="center",
            stretch=False,
        )
        self.tree.column(
            "title", width=self._scaled(430), minwidth=self._scaled(220), anchor="w", stretch=True
        )
        self.tree.column(
            "duration",
            width=self._scaled(72),
            minwidth=self._scaled(72),
            anchor="center",
            stretch=False,
        )
        self.tree.column(
            "status",
            width=self._scaled(84),
            minwidth=self._scaled(84),
            anchor="center",
            stretch=False,
        )
        self.tree.tag_configure("ok", foreground=OK)
        self.tree.tag_configure("fail", foreground=ERROR)
        self.tree.tag_configure("busy", foreground=ACCENT_DARK)
        tree_scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Double-1>", self._on_tree_double)

        # --- options -------------------------------------------------------
        options = tk.Frame(wrap, bg=BG)
        options.pack(fill="x", pady=(12, 0))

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

        # --- selection + download -----------------------------------------
        action_row = tk.Frame(wrap, bg=BG)
        action_row.pack(fill="x", pady=(12, 0))
        self.count = tk.Label(action_row, text="已选 0 / 0", bg=BG, fg=MUTED, font=FONT_LABEL)
        self.count.pack(side="left")
        self.select_all_button = self._flat_button(action_row, "全选", lambda: self._select("all"))
        self.select_all_button.pack(side="left", padx=(14, 0))
        self.select_none_button = self._flat_button(
            action_row, "取消勾选", lambda: self._select("none")
        )
        self.select_none_button.pack(side="left", padx=(12, 0))
        self.invert_button = self._flat_button(action_row, "反选", lambda: self._select("invert"))
        self.invert_button.pack(side="left", padx=(12, 0))

        self.action = tk.Button(
            action_row,
            text="下载选中 (0)",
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
            padx=20,
            pady=8,
        )
        self.action.pack(side="right")

        self.progress = ttk.Progressbar(
            wrap, mode="determinate", maximum=100, style="Slim.Horizontal.TProgressbar"
        )
        self.progress.pack(fill="x", pady=(12, 0))

        # Status text keeps the left side; the two result links appear on the
        # right once there is a file, so nothing has to be reserved up front.
        status_row = tk.Frame(wrap, bg=BG)
        status_row.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(
            status_row,
            text="粘贴链接，点「解析」后勾选要下载的视频",
            bg=BG,
            fg=MUTED,
            font=FONT_LABEL,
        )
        self.status.pack(side="left")
        self.open_file = self._flat_button(status_row, "打开文件", self._open_file)
        self.open_folder = self._flat_button(status_row, "打开文件夹", self._open_folder)

        self._refresh_hint()
        self._refresh_tree()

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
        """Start at WIDTH with the natural height; the list grows with the window."""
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

    # -- the list -------------------------------------------------------

    def _visible_indices(self) -> list[int]:
        query = self.search_var.get().strip().lower()
        if not query:
            return list(range(len(self.entries)))
        return [
            index
            for index, entry in enumerate(self.entries)
            if query in entry.title.lower() or query in (entry.uploader or "").lower()
        ]

    def _refresh_tree(self, *_args) -> None:
        for iid in list(self.tree.get_children()):
            self.tree.delete(iid)
        for index in self._visible_indices():
            entry = self.entries[index]
            status = self.statuses[index]
            tags = ()
            if status == "完成":
                tags = ("ok",)
            elif status == "失败":
                tags = ("fail",)
            elif status:
                tags = ("busy",)
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    CHECKED if index in self.checked else UNCHECKED,
                    entry.title,
                    human_duration(entry.duration),
                    status,
                ),
                tags=tags,
            )
        self._refresh_counts()

    def _refresh_counts(self) -> None:
        self.count.configure(text=f"已选 {len(self.checked)} / {len(self.entries)}")
        self.action.configure(text=f"下载选中 ({len(self.checked)})")
        if self.running or self.parsing or not self.checked:
            self.action.configure(state="disabled")
        else:
            self.action.configure(state="normal")

    def _toggle(self, index: int) -> None:
        if self.running or self.parsing:
            return
        if index in self.checked:
            self.checked.discard(index)
        else:
            self.checked.add(index)
        self._refresh_tree()

    def _select(self, mode: str) -> None:
        if self.running or self.parsing:
            return
        visible = self._visible_indices()
        if mode == "all":
            self.checked.update(visible)
        elif mode == "none":
            self.checked.difference_update(visible)
        elif mode == "invert":
            for index in visible:
                if index in self.checked:
                    self.checked.discard(index)
                else:
                    self.checked.add(index)
        self._refresh_tree()

    def _on_tree_click(self, event) -> str | None:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return None
        if self.tree.identify_column(event.x) != "#1":
            return None
        iid = self.tree.identify_row(event.y)
        if iid:
            self._toggle(int(iid))
            return "break"
        return None

    def _on_tree_double(self, event) -> None:
        if self.tree.identify_column(event.x) == "#1":
            return
        iid = self.tree.identify_row(event.y)
        if iid:
            self._toggle(int(iid))

    # -- parsing --------------------------------------------------------

    def parse(self) -> None:
        if self.running or self.parsing:
            return
        text = self.entry.get("1.0", "end").strip()
        links = find_links(text)
        if not links and text:
            links = [text]
        if not links:
            self._say("先把 B 站视频链接粘到上面。", ERROR)
            self.entry.focus_set()
            return
        self.parsing = True
        self.parse_button.configure(state="disabled")
        self._refresh_counts()
        self._say("正在解析链接…")
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(14)
        self._indeterminate = True
        extra = self._account_kwargs()
        threading.Thread(target=self._parse_worker, args=(links, extra), daemon=True).start()

    def _parse_worker(self, links: list[str], extra: dict) -> None:
        found: list[Entry] = []
        errors: list[ExtractError] = []
        for url in links:
            try:
                found.extend(list_entries(url, **extra))
            except ExtractError as exc:
                errors.append(exc)
            except Exception as exc:  # noqa: BLE001 - a window must not die on a surprise
                errors.append(ExtractError("unknown", str(exc)))
        self.events.put(("parsed", (found, errors)))

    def _on_parsed(self, found: list[Entry], errors: list[ExtractError]) -> None:
        self.parsing = False
        self._determinate()
        self.progress["value"] = 0
        self.parse_button.configure(state="normal")
        existing = {entry.url for entry in self.entries}
        added = 0
        for entry in found:
            if entry.url in existing:
                continue
            existing.add(entry.url)
            self.entries.append(entry)
            self.statuses.append("")
            added += 1
        if added == 1:
            self.checked.add(len(self.entries) - 1)

        if errors and not found:
            self._say(HINTS.get(errors[-1].code, HINTS["unknown"]), ERROR)
        elif errors:
            hint = HINTS.get(errors[-1].code, HINTS["unknown"])
            self._say(f"部分失败：{_ellipsis(hint, 20)}", ERROR)
        elif not found:
            self._say("没有解析到视频。", ERROR)
        elif added:
            self._say(f"解析完成 · {added} 个视频", OK)
        else:
            self._say("这些视频已经在列表里了。", MUTED)
        self._refresh_tree()

    # -- small actions --------------------------------------------------

    def _refresh_hint(self) -> None:
        text = {
            "mp3": "粘贴链接 → 解析 → 勾选，声音存成 mp3",
            "m4a": "粘贴链接 → 解析 → 勾选，声音存成 m4a（原始音质）",
            "mp4": "粘贴链接 → 解析 → 勾选，整段视频存成 mp4",
        }.get(self.format.get(), "粘贴链接 → 解析 → 勾选 → 下载")
        self.hint.configure(text=text)

    def _refresh_folder(self) -> None:
        desktop = "桌面\\B站音频、视频" if os.name == "nt" else "桌面/B站音频、视频"
        shown = desktop if self.out_dir == DEFAULT_OUT else _ellipsis(str(self.out_dir), 46)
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

    # -- downloading ----------------------------------------------------

    def _with_prefix(self, text: str) -> str:
        if self._total > 1:
            return f"第 {self._index}/{self._total} 个 · {text}"
        return text

    def start(self) -> None:
        if self.running or self.parsing:
            return
        indices = sorted(self.checked)
        if not indices:
            self._say("先勾选要下载的视频。", ERROR)
            return
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._say("这个文件夹没法写入，换一个保存位置。", ERROR)
            return

        self.running = True
        self._title = None
        self._fmt = self.format.get()
        self._total = len(indices)
        self._index = 0
        self._ok = 0
        self._failures = []
        self.parse_button.configure(state="disabled")
        self.action.configure(state="disabled", text="正在下载…")
        self.open_file.pack_forget()
        self.open_folder.pack_forget()
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.start(14)
        self._indeterminate = True
        for index in indices:
            self.statuses[index] = "等待中"
        self._refresh_tree()
        self._say("正在解析链接…" if self._total == 1 else "正在准备队列…")

        extra = self._account_kwargs()
        items = [(index, self.entries[index].url) for index in indices]
        threading.Thread(target=self._work, args=(items, self._fmt, extra), daemon=True).start()

    def _work(self, items: list[tuple[int, str]], fmt: str, extra: dict) -> None:
        for order, (entry_index, url) in enumerate(items, 1):
            self.events.put(("item", (order, entry_index, url)))

            def hook(info: dict) -> None:
                self.events.put(("hook", info))

            try:
                result = extract(url, self.out_dir, fmt, hook=hook, **extra)
            except ExtractError as exc:
                self.events.put(("failed", (order, entry_index, url, exc)))
            except Exception as exc:  # noqa: BLE001 - a window must not die on a surprise
                self.events.put(
                    ("failed", (order, entry_index, url, ExtractError("unknown", str(exc))))
                )
            else:
                self.events.put(("done", (order, entry_index, result)))
        self.events.put(("finished", None))

    def _pump(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "hook":
                    self._on_hook(payload)
                elif kind == "parsed":
                    self._on_parsed(*payload)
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

    def _on_item(self, order: int, entry_index: int, url: str) -> None:
        self._index = order
        self._title = None
        self.statuses[entry_index] = "下载中"
        self._refresh_tree()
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

    def _on_done(self, order: int, entry_index: int, result: Extraction) -> None:
        self._ok += 1
        self.result = result
        self.statuses[entry_index] = "完成"
        self._finish_bar()
        if self._total == 1:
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
        self._refresh_tree()

    def _on_failed(self, order: int, entry_index: int, url: str, exc: ExtractError) -> None:
        self._failures.append(exc)
        self.statuses[entry_index] = "失败"
        self._determinate()
        self.progress["value"] = 0
        hint = HINTS.get(exc.code, HINTS["unknown"])
        if exc.code == "unknown" and exc.args:
            hint = f"{hint}（{_ellipsis(str(exc.args[0]), 60)}）"
        self._say(self._with_prefix(hint), ERROR)
        self._refresh_tree()

    def _on_finished(self) -> None:
        self.running = False
        self.parse_button.configure(state="normal")
        self._refresh_counts()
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
        if self.running or self.parsing:
            from tkinter import messagebox

            if not messagebox.askokcancel(TITLE, "还在处理，关掉窗口会中断。确定要关吗？"):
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
