"""Command line shell around :mod:`bili_audio.core`.

Three output modes:

* ``--json``  machine readable, one JSON object on stdout;
* ``-q``      only the saved path on stdout (also the default when piped);
* default     human friendly: header, live progress, result card on stderr.

Running without arguments prints a short welcome screen instead of an
argparse error, because the most common way to start this tool is a
double-click on a launcher.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence

from . import __version__
from .core import DEFAULT_NAMING, FORMATS, Extraction, extract, probe
from .errors import ExtractError
from .style import (
    Style,
    color_enabled,
    human_bytes,
    human_duration,
    human_eta,
    human_speed,
    progress_bar,
)

EXIT_CODES = {
    "bad-format": 2,
    "bad-input": 2,
    "unavailable": 3,
    "auth-required": 4,
    "rate-limited": 5,
    "network": 6,
    "missing-output": 7,
    "unknown": 1,
}

HINTS = {
    "bad-format": "格式不支持",
    "bad-input": "链接或参数不对",
    "unavailable": "视频不可用（已删除、地区限制或稿件不可见）",
    "auth-required": "需要登录或购买，可用 --cookies-from-browser edge 或 --cookies cookies.txt",
    "rate-limited": "请求太快被限流，等几分钟再试",
    "network": "网络问题，重试即可",
    "missing-output": "下载完成但找不到文件，检查目录权限",
    "unknown": "未知错误",
}


class Pretty:
    """Human output. Progress goes to stderr so stdout stays clean."""

    def __init__(self, stream=None) -> None:
        self.stream = stream or sys.stderr
        self.style = Style(color_enabled(self.stream))
        self.line_open = False
        self.parsing_open = False
        self.title_shown = False
        self.download_done = False
        self.post_started = False

    # -- openings -------------------------------------------------------

    def header(self) -> None:
        name = self.style("bili-audio", "bold", "cyan")
        version = self.style(__version__, "gray")
        self.stream.write(f"\n  {name} {version}\n\n")

    def parsing(self) -> None:
        dim = self.style("正在解析链接…", "gray")
        self.stream.write(f"  {self.style('·', 'gray')} {dim}")
        self.stream.flush()
        self.parsing_open = True

    def welcome(self) -> None:
        s = self.style
        write = self.stream.write
        write(f"\n  {s('bili-audio', 'bold', 'cyan')} {s(__version__, 'gray')}\n")
        write(f"  {s('把 B 站视频里的声音或整段视频存到本地', 'gray')}\n\n")
        write(f"  {s('用法', 'bold')}\n")
        write("    bili-audio <链接或 BV 号> [选项]\n\n")
        write(f"  {s('例子', 'bold')}\n")
        write(f"    bili-audio BV1saCezhEDj              {s('默认 m4a，不重编码', 'gray')}\n")
        write(f"    bili-audio BV1saCezhEDj -f mp3       {s('转成 mp3', 'gray')}\n")
        write(f"    bili-audio BV1saCezhEDj -f mp4       {s('存整段视频', 'gray')}\n")
        write(f"    bili-audio BV1saCezhEDj -o D:\\音乐    {s('存到指定文件夹', 'gray')}\n\n")
        write(f"  {s('全部选项：bili-audio --help', 'gray')}\n\n")

    # -- yt-dlp hooks ---------------------------------------------------

    def hook(self, info: dict) -> None:
        """Receives yt-dlp progress / post-processor dictionaries."""
        if not self.title_shown:
            title = (info.get("info_dict") or {}).get("title") or info.get("title")
            if title:
                if self.parsing_open:
                    self.stream.write("\r" + " " * 72 + "\r")
                    self.parsing_open = False
                self.stream.write(f"  {self.style('·', 'gray')} {self.style(title, 'bold')}\n")
                self.title_shown = True

        status = info.get("status")

        # Post-processor events carry the processor name; keep them separate so
        # a slow transcode still shows something.
        if info.get("postprocessor"):
            if status == "started" and not self.post_started:
                self.post_started = True
                self._end_line()
                self.stream.write(f"  {self.style('·', 'gray')} 正在转码…\n")
            return

        if status == "downloading":
            self._progress(info)
            return

        # yt-dlp reports "finished" more than once (per file and per fragment);
        # print the line only for the first one.
        if status == "finished" and not self.download_done:
            self.download_done = True
            self._end_line()
            self.stream.write(f"  {self.style('·', 'gray')} 下载完成，正在处理…\n")

    def _progress(self, info: dict) -> None:
        total = info.get("total_bytes") or info.get("total_bytes_estimate") or 0
        done = info.get("downloaded_bytes") or 0
        fraction = (done / total) if total else 0.0
        bar = self.style(progress_bar(fraction), "cyan")
        speed = human_speed(info.get("speed"))
        eta = human_eta(info.get("eta"))
        line = f"  {bar} {fraction * 100:3.0f}%  {speed}  ETA {eta}"
        self.stream.write("\r" + line + "   ")
        self.stream.flush()
        self.line_open = True

    def _end_line(self) -> None:
        if self.line_open:
            self.stream.write("\r" + " " * 72 + "\r")
            self.stream.flush()
            self.line_open = False

    # -- endings --------------------------------------------------------

    def saved(self, result: Extraction) -> None:
        self._end_line()
        size = human_bytes(result.size)
        length = human_duration(result.duration)
        marked = self.style("✔", "green")
        path = self.style(str(result.file), "bold")
        self.stream.write(f"  {marked} 已保存 {path}\n")
        self.stream.write(f"    {self.style(size, 'gray')} · {self.style(length, 'gray')}\n\n")
        self.stream.flush()

    def skipped(self, result: Extraction) -> None:
        self._end_line()
        self.stream.write(f"  {self.style('·', 'gray')} 已存在，跳过：{result.file}\n\n")

    def failure(self, exc: ExtractError) -> None:
        self._end_line()
        hint = HINTS.get(exc.code, "未知错误")
        code = self.style(f"({exc.code})", "gray")
        self.stream.write(f"\n  {self.style('✖', 'red')} {hint} {code}\n")
        if exc.code == "unknown" and exc.args:
            self.stream.write(f"    {self.style(str(exc.args[0]), 'gray')}\n")
        self.stream.write("\n")


def build_parser(show_all: bool = False) -> argparse.ArgumentParser:
    def _hidden_help(text: str) -> str:
        """Hide an option from the default help but keep it working."""
        return text if show_all else argparse.SUPPRESS

    epilog = (
        "示例:\n"
        "  bili-audio BV1saCezhEDj            默认 m4a，不重新编码\n"
        "  bili-audio BV1saCezhEDj -f mp3     转成 mp3\n"
        "  bili-audio BV1saCezhEDj -f mp4     存整段视频\n"
        "  bili-audio BV1saCezhEDj -o D:\\音乐  存到指定文件夹\n"
        "  bili-audio BV1saCezhEDj --dry-run  只看信息，不下载\n"
    )
    if not show_all:
        epilog += "\n进阶选项（限速、命名模板、JSON 输出等）：bili-audio --all\n"

    parser = argparse.ArgumentParser(
        prog="bili-audio",
        add_help=False,
        description="把 B 站视频的音轨或整段视频保存成本地文件（ffmpeg 已内置）。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=epilog,
    )
    # argparse ships English section titles; this tool speaks Chinese.
    parser._positionals.title = "参数"
    parser._optionals.title = "其他选项"
    parser.add_argument("-h", "--help", action="help", help="显示帮助并退出。")
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="显示版本号并退出。",
    )
    parser.add_argument("url", nargs="?", help="视频链接、BV 号或 av 号。")

    common = parser.add_argument_group("常用")
    common.add_argument("-o", "--out", default=".", help="输出目录，默认当前目录。")
    common.add_argument(
        "-f",
        "--format",
        default="m4a",
        choices=FORMATS,
        help="m4a 保持原始音频不重编码（默认）；mp3/opus/wav 转码；mp4 存整段视频。",
    )
    common.add_argument("--dry-run", action="store_true", help="只读取信息，不下载。")
    common.add_argument("--cookies", help="浏览器导出的 cookies.txt，用于高码率。")
    common.add_argument(
        "--cookies-from-browser",
        metavar="浏览器",
        help="直接读浏览器里已登录的 B 站账号：edge / chrome / firefox。",
    )

    # Everything below is real functionality kept out of the default help so the
    # tool reads as one command with a few flags. `bili-audio --all` lists them,
    # and they keep working when typed.
    extra = _hidden_help
    advanced = parser.add_argument_group("进阶")
    advanced.add_argument(
        "--naming",
        default=DEFAULT_NAMING,
        help=extra("yt-dlp 命名模板，例如 %%(uploader)s/%%(title)s。"),
    )
    advanced.add_argument("--limit-rate", help=extra("限速，如 2M / 500k。"))
    advanced.add_argument(
        "--no-rate-limit", action="store_true", help=extra("关闭默认的礼貌限速。")
    )
    advanced.add_argument(
        "--skip-existing", action="store_true", help=extra("已下载过就跳过。")
    )
    advanced.add_argument(
        "--safe-names",
        action="store_true",
        help=extra("按 Windows 规则清理文件名（保留中文）。"),
    )
    advanced.add_argument(
        "--json", action="store_true", help=extra("输出 JSON，方便脚本调用。")
    )
    advanced.add_argument(
        "-q", "--quiet", action="store_true", help=extra("只输出保存的文件路径。")
    )
    advanced.add_argument(
        "--no-color", action="store_true", help=extra("不使用颜色。")
    )
    advanced.add_argument(
        "--all", action="store_true", help=extra("显示完整选项列表（含进阶）。")
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.all:
        print(build_parser(show_all=True).format_help())
        return 0

    if args.no_color:
        os.environ["NO_COLOR"] = "1"

    if not args.url:
        Pretty(stream=sys.stdout).welcome()
        return 0

    if args.dry_run:
        return _dry_run(args)

    if args.json or args.quiet or not sys.stdout.isatty():
        return _plain(args)

    ui = Pretty()
    ui.header()
    ui.parsing()
    try:
        result = _run(args, ui.hook)
    except ExtractError as exc:
        ui.failure(exc)
        return EXIT_CODES.get(exc.code, 1)

    if result.skipped:
        ui.skipped(result)
    else:
        ui.saved(result)
    return 0


def _run(args: argparse.Namespace, hook=None) -> Extraction:
    return extract(
        args.url,
        args.out,
        args.format,
        cookies=args.cookies,
        cookies_from_browser=args.cookies_from_browser,
        naming=args.naming,
        limit_rate=args.limit_rate,
        rate_limit=not args.no_rate_limit,
        skip_existing=args.skip_existing,
        safe_names=args.safe_names,
        hook=hook,
    )


def _dry_run(args: argparse.Namespace) -> int:
    try:
        info = probe(
            args.url, cookies=args.cookies, cookies_from_browser=args.cookies_from_browser
        )
    except ExtractError as exc:
        return _fail(args, exc)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0

    title = info.get("title") or "(无标题)"
    bits = [human_duration(info.get("duration"))]
    if info.get("uploader"):
        bits.append(str(info["uploader"]))
    print(f"{title}  ({' · '.join(bits)})")
    return 0


def _plain(args: argparse.Namespace) -> int:
    try:
        result = _run(args)
    except ExtractError as exc:
        return _fail(args, exc)
    if args.json:
        payload = {
            "ok": True,
            "file": str(result.file),
            "bytes": result.size,
            "skipped": result.skipped,
            "title": result.title,
            "duration": result.duration,
        }
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(result.file)
    return 0


def _fail(args: argparse.Namespace, exc: ExtractError) -> int:
    if args.json:
        payload = {
            "ok": False,
            "code": exc.code,
            "message": str(exc.args[0]) if exc.args else "",
        }
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
    else:
        Pretty().failure(exc)
    return EXIT_CODES.get(exc.code, 1)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
