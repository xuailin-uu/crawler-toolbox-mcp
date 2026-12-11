import re
from urllib.parse import urlsplit

from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import WarningItem
from backend.src.schemas.requests import RequestField, RequestResult

TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")


def reject(message="请求包含未支持或不能等价转换的语法。"):
    raise ToolboxError("UNSUPPORTED_INPUT", message)


def header(name, value):
    if not TOKEN.fullmatch(name) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ToolboxError("INVALID_INPUT", "Header 名称或值包含非法字符。")
    return RequestField(name=name, value=value)


def finish(spec, limits):
    if not TOKEN.fullmatch(spec.method):
        raise ToolboxError("INVALID_INPUT", "HTTP 方法无效。")
    try:
        url = urlsplit(spec.url)
        valid = url.scheme in ("http", "https") and url.hostname and url.port != 0
    except ValueError:
        valid = False
    if not valid or any(ord(c) <= 32 or ord(c) == 127 for c in spec.url):
        raise ToolboxError("INVALID_INPUT", "需要完整且无空白或控制字符的 HTTP/HTTPS URL。")
    # Raw components: no decoding or reconstruction of signed query strings.
    query = spec.url.split("#", 1)[0].partition("?")[2]
    spec.query = (
        [
            RequestField(name=p.partition("=")[0], value=p.partition("=")[2] if "=" in p else None)
            for p in query.split("&")
        ]
        if query
        else []
    )
    if len(spec.headers) + len(spec.query) > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "请求字段数量超过上限。")
    result = RequestResult(
        spec=spec,
        warnings=[
            WarningItem(
                code="CLIENT_SEMANTICS",
                message="客户端可能规范化 URL、补默认头或改变传输行为；转换不保证线上字节一致。",
            )
        ],
    )

    if spec.body.kind == "file_reference":
        result.warnings.append(
            WarningItem(
                code="FILE_REFERENCE", message="仅保留文件引用，未读取；执行生成文本可能访问文件。"
            )
        )
    return result
