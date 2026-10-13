import re
from urllib.parse import unquote, unquote_plus, urlsplit

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatResult, TextInput, UrlInput, WarningItem


def _decode_query(text, mode):
    if re.search(r"%(?![0-9A-Fa-f]{2})", text):
        raise ToolboxError("INVALID_INPUT", "query 包含非法百分号编码。")
    try:
        decode = unquote_plus if mode == "form" else unquote
        return decode(text, encoding="utf-8", errors="strict")
    except UnicodeError:
        raise ToolboxError("INVALID_INPUT", "query 百分号字节不是有效 UTF-8。") from None


def format_url(request: UrlInput, limits: Limits) -> FormatResult:
    if any(ord(char) <= 32 or ord(char) == 127 for char in request.text):
        raise ToolboxError("INVALID_INPUT", "URL 不接受空白或控制字符。")
    try:
        parts = urlsplit(request.text)
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
            raise ValueError
        _ = parts.port
    except ValueError:
        raise ToolboxError("INVALID_INPUT", "仅支持合法的绝对 HTTP/HTTPS URL。") from None
    rows = []
    # Keep empty segments, blank values and the distinction between 'a' and 'a='.
    has_query = "?" in request.text.split("#", 1)[0]
    for segment in parts.query.split("&") if has_query else []:
        if len(rows) >= limits.max_items:
            raise ToolboxError("ITEM_LIMIT", "query 条目超过上限。")
        name, equals, value = segment.partition("=")
        rows.append(
            {
                "raw": segment,
                "name": _decode_query(name, request.query_mode),
                "value": _decode_query(value, request.query_mode),
                "has_equals": bool(equals),
            }
        )
    return FormatResult(
        format="url",
        text=request.text,
        items=rows,
        warnings=[
            WarningItem(
                code="RAW_URL_PRESERVED",
                message="原始 URL 保持不变；仅解码 query 展示项一次，不重建签名 URL。",
            )
        ],
    )


def format_text(request: TextInput, limits: Limits) -> FormatResult:
    text = request.text.replace("\r\n", "\n").replace("\r", "\n")
    warnings = []
    if request.strip_trailing_spaces:
        text = "\n".join(line.rstrip(" \t") for line in text.split("\n"))
        warnings.append(
            WarningItem(code="TRAILING_SPACE_REMOVED", message="已按显式选项删除行尾空格及 Tab。")
        )
    if request.line_ending == "crlf":
        text = text.replace("\n", "\r\n")
    if text != request.text:
        warnings.append(
            WarningItem(
                code="TEXT_WHITESPACE_CHANGED",
                message="空白已变更；请勿直接替换签名原文或空白敏感数据。",
            )
        )
    return FormatResult(format="text", text=text, warnings=warnings)
