import json
from dataclasses import dataclass

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.utils.bounds import utf8_size


@dataclass(frozen=True)
class JsonNumber:
    raw: str


def render_tree(value, indent: int, limits: Limits, *, python: bool = False, compact=False) -> str:
    chunks = []
    size = 0
    for chunk in _render(value, indent, python, compact):
        size += utf8_size(chunk)
        if size > limits.max_output_bytes:
            raise ToolboxError("OUTPUT_LIMIT", "格式化文本超过输出字节上限。")
        chunks.append(chunk)
    return "".join(chunks)


def _render(value, indent, python, compact, level=0):
    if not isinstance(value, (dict, list)):
        if isinstance(value, JsonNumber):
            yield value.raw
        else:
            yield repr(value) if python else json.dumps(value, ensure_ascii=False, allow_nan=False)
        return
    is_dict = isinstance(value, dict)
    opening, closing = ("{", "}") if is_dict else ("[", "]")
    yield opening
    rows = list(value.items()) if is_dict else value
    for index, row in enumerate(rows):
        if index:
            yield ","
        if not compact:
            yield "\n" + " " * indent * (level + 1)
        if is_dict:
            key, item = row
            yield repr(key) if python else json.dumps(key, ensure_ascii=False)
            yield ":" if compact else ": "
        else:
            item = row
        yield from _render(item, indent, python, compact, level + 1)
    if rows and not compact:
        yield "\n" + " " * indent * level
    yield closing
