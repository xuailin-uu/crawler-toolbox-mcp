import re

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import CookiesInput, FormatResult, HeadersInput, WarningItem

TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
COMBINED_COOKIE = re.compile(r",\s*[!#$%&'*+.^_`|~0-9A-Za-z-]+\s*=")


def _lines(text: str) -> list[str]:
    if "\r" in text.replace("\r\n", ""):
        raise ToolboxError("INVALID_INPUT", "禁止孤立 CR 字符。")
    lines = text.replace("\r\n", "\n").split("\n")
    # Permit one final line terminator, but not internal blank lines / a hidden body.
    if lines[-1] == "":
        lines.pop()
    if any(not line or line[0] in " \t" for line in lines):
        raise ToolboxError("INVALID_INPUT", "不支持空白行或折叠字段。")
    return lines


def _field(text: str, delimiter: str, *, flag=False):
    name, separator, value = text.partition(delimiter)
    name = name.strip(" \t")
    value = value.strip(" \t") if separator else None
    if not TOKEN.fullmatch(name) or (not separator and not flag):
        raise ToolboxError("INVALID_INPUT", "字段名称或分隔符无效。")
    if value is not None and any(
        ord(char) < 32 and char != "\t" or ord(char) == 127 for char in value
    ):
        raise ToolboxError("INVALID_INPUT", "字段值包含控制字符。")
    return {"name": name, "value": value}


def _limit(items, limits):
    if len(items) > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "字段条目超过上限。")


def format_headers(request: HeadersInput, limits: Limits) -> FormatResult:
    rows = []
    for line in _lines(request.text):
        if ":" not in line or not TOKEN.fullmatch(line.partition(":")[0]):
            raise ToolboxError("INVALID_INPUT", "仅支持每行 Name: value 的 Header 字段。")
        rows.append(_field(line, ":"))
        _limit(rows, limits)
    separator = "\r\n" if request.line_ending == "crlf" else "\n"
    return FormatResult(
        format="headers",
        text=separator.join(f"{row['name']}: {row['value']}" for row in rows),
        items=rows,
        warnings=[
            WarningItem(
                code="FIELD_WHITESPACE",
                message="保留重复项及顺序；规范化字段边缘空白，不输出请求起始行或 body。",
            )
        ],
    )


def _cookie_parts(line, limits, *, set_cookie=False):
    if "\r" in line or "\n" in line:
        raise ToolboxError("INVALID_INPUT", "Cookie 值禁止 CR/LF。")
    if COMBINED_COOKIE.search(line):
        raise ToolboxError("UNSUPPORTED_INPUT", "不支持逗号合并 Cookie；Set-Cookie 须逐行提供。")
    parts = line.split(";")
    _limit(parts, limits)
    rows = [_field(part, "=", flag=set_cookie and index > 0) for index, part in enumerate(parts)]
    for index, row in enumerate(rows):
        value = row["value"]
        if value is not None and ('"' in value or "\\" in value):
            # RFC cookie-octet excludes semicolons and backslashes, even inside quotes.
            if index > 0 and set_cookie or not (value.startswith('"') and value.endswith('"')):
                raise ToolboxError("UNSUPPORTED_INPUT", "不支持非标准 Cookie 引号或转义。")
            inner = value[1:-1]
            if '"' in inner or "\\" in inner:
                raise ToolboxError("INVALID_INPUT", "Cookie 引号内容无效。")
        if not set_cookie or index == 0:
            raw = value[1:-1] if value and value.startswith('"') else value or ""
            if any(
                not (
                    ord(c) == 33
                    or 35 <= ord(c) <= 43
                    or 45 <= ord(c) <= 58
                    or 60 <= ord(c) <= 91
                    or 93 <= ord(c) <= 126
                )
                for c in raw
            ):
                raise ToolboxError("INVALID_INPUT", "Cookie 值不符合 ASCII cookie-octet 范围。")
    return rows


def format_cookies(request: CookiesInput, limits: Limits) -> FormatResult:
    lines = _lines(request.text) if request.kind == "set-cookie" else [request.text]
    rows = []
    output = []
    for line_index, line in enumerate(lines):
        parts = _cookie_parts(line, limits, set_cookie=request.kind == "set-cookie")
        for index, part in enumerate(parts):
            rows.append(
                {
                    **part,
                    "line": str(line_index),
                    "attribute": index > 0 if request.kind == "set-cookie" else False,
                }
            )
        _limit(rows, limits)
        output.append(
            "; ".join(
                part["name"] + ("=" + part["value"] if part["value"] is not None else "")
                for part in parts
            )
        )
    return FormatResult(
        format=request.kind,
        text="\n".join(output),
        items=rows,
        warnings=[
            WarningItem(
                code="FIELD_WHITESPACE", message="保留同名项、属性和顺序；规范化分号边缘空白。"
            )
        ],
    )
