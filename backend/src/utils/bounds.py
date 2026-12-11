import io
import tokenize

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatInput


def utf8_size(text: str) -> int:
    try:
        return len(text.encode("utf-8"))
    except UnicodeError:
        raise ToolboxError("INVALID_INPUT", "文本包含非法 Unicode 代理字符。") from None


def check_input(text: str, limits: Limits) -> None:
    if utf8_size(text) > limits.max_input_bytes:
        raise ToolboxError("INPUT_LIMIT", "输入超过 UTF-8 字节上限。")


def check_request(request, limits):
    if isinstance(request, FormatInput):
        check_input(request.text, limits)
        return

    # Check strings before JSON serialization, which may otherwise mask invalid Unicode.
    def check_strings(value):
        if isinstance(value, str):
            check_input(value, limits)
        elif isinstance(value, dict):
            for item in value.values():
                check_strings(item)
        elif isinstance(value, list):
            for item in value:
                check_strings(item)

    check_strings(request.model_dump())
    check_input(request.model_dump_json(), limits)


def check_brackets(text: str, limits: Limits, *, python_literal: bool = False) -> None:
    """Bound nesting before recursive parsers, without counting delimiters inside strings."""
    if python_literal:
        try:
            tokens = tokenize.generate_tokens(io.StringIO(text).readline)
            symbols = (token.string for token in tokens if token.type == tokenize.OP)
            _count_depth(symbols, limits)
        except (tokenize.TokenError, IndentationError):
            raise ToolboxError("INVALID_INPUT", "Python 字面量语法无效。") from None
        return
    depth = 0
    quoted = escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > limits.max_depth:
                raise ToolboxError("DEPTH_LIMIT", "嵌套超过上限。")
        elif char in "]}":
            depth -= 1


def _count_depth(symbols, limits: Limits) -> None:
    depth = count = 0
    for symbol in symbols:
        count += 1
        if count > limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "语法节点超过上限。")
        if symbol in ("[", "{", "("):
            depth += 1
            if depth > limits.max_depth:
                raise ToolboxError("DEPTH_LIMIT", "嵌套超过上限。")
        elif symbol in ("]", "}", ")"):
            depth -= 1
