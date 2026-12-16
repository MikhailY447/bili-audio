"""One error type and one classifier, shared by the CLI and the DSH plugin.

yt-dlp reports failures as free-form English text. Callers should not have to
parse that, so every failure is mapped onto a stable ``code`` here.
"""

from __future__ import annotations

# Ordered: the first matching group wins, so put the specific ones first.
_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "auth-required",
        (
            "login",
            "log in",
            "sign in",
            "cookies",
            "members-only",
            "members only",
            "premium",
            "subscription",
            "only available to",
            "purchase",
            "could not copy chrome cookie",
            "大会员",
            "需要登录",
        ),
    ),
    (
        "rate-limited",
        (
            "http error 412",
            "http error 429",
            "too many requests",
            "captcha",
            "风控",
            "请求过于频繁",
        ),
    ),
    (
        "unavailable",
        (
            "private video",
            "video unavailable",
            "is unavailable",
            "has been deleted",
            "may be deleted",
            "deleted or geo-restricted",
            "geo-restricted",
            "does not exist",
            "not available in your country",
            "been removed",
            "requested format is not available",
            "稿件不可见",
            "已被删除",
            "不存在",
        ),
    ),
    (
        "bad-input",
        (
            "unsupported url",
            "is not a valid url",
            "unable to extract",
            "no video formats found",
        ),
    ),
    (
        "network",
        (
            "timed out",
            "timeout",
            "connection",
            "getaddrinfo",
            "ssl",
            "network is unreachable",
            "remote end closed",
            "unable to download webpage",
        ),
    ),
)


class ExtractError(RuntimeError):
    """A failed extraction carrying a stable machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code

    def __str__(self) -> str:
        return f"[{self.code}] {super().__str__()}"


def classify(exc: Exception) -> ExtractError:
    """Map a yt-dlp failure onto an :class:`ExtractError`.

    The rules are heuristic, so an unmatched failure keeps its original
    message under the ``unknown`` code instead of being swallowed.
    """
    message = str(exc).strip() or exc.__class__.__name__
    lowered = message.lower()
    for code, needles in _RULES:
        if any(needle in lowered for needle in needles):
            return ExtractError(code, message)
    return ExtractError("unknown", message)
