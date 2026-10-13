import ast
import json
import math

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatResult, IndentedInput, JsonInput, WarningItem
from backend.src.utils.bounds import check_brackets, utf8_size
from backend.src.utils.rendering import JsonNumber, render_tree


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ToolboxError("DUPLICATE_KEY", "JSON 对象存在重复键；已拒绝覆盖。")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ToolboxError("INVALID_INPUT", "JSON 不接受 NaN 或 Infinity。")


def _check_nodes(value, limits: Limits) -> None:
    pending = [value]
    count = 0
    while pending:
        item = pending.pop()
        count += 1
        if count > limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "数据节点超过上限。")
        if isinstance(item, str):
            utf8_size(item)
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


def format_json(request: JsonInput, limits: Limits) -> FormatResult:
    check_brackets(request.text, limits)
    try:
        value = json.loads(
            request.text,
            object_pairs_hook=_pairs,
            parse_int=JsonNumber,
            parse_float=JsonNumber,
            parse_constant=_invalid_constant,
        )
    except (ValueError, RecursionError):
        raise ToolboxError("INVALID_INPUT", "JSON 语法无效。") from None
    _check_nodes(value, limits)
    text = render_tree(value, request.indent, limits, compact=request.mode == "compact")
    return FormatResult(
        format="json",
        text=text,
        warnings=[
            WarningItem(
                code="LEXICAL_NORMALIZATION",
                message="保留数字字面量及键顺序；空白与字符串转义可能规范化。",
            )
        ],
    )


def _literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool, type(None)):
        if isinstance(node.value, float) and not math.isfinite(node.value):
            raise ToolboxError("UNSUPPORTED_INPUT", "不支持非有限浮点数。")
        if type(node.value) is int:
            try:
                str(node.value)
            except ValueError:
                raise ToolboxError(
                    "UNSUPPORTED_INPUT", "整数超出 Python 十进制显示限制。"
                ) from None
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        if not isinstance(node.operand, ast.Constant) or type(node.operand.value) not in (
            int,
            float,
        ):
            raise ToolboxError("UNSUPPORTED_INPUT", "仅支持数字字面量的正负号。")
        value = _literal(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.List):
        return [_literal(item) for item in node.elts]
    if isinstance(node, ast.Dict):
        return _dict_literal(node)
    raise ToolboxError("UNSUPPORTED_INPUT", "仅支持 dict/list 和标量字面量；拒绝代码与其他类型。")


def _dict_literal(node):
    result = {}
    for key_node, value_node in zip(node.keys, node.values, strict=True):
        if key_node is None:
            raise ToolboxError("UNSUPPORTED_INPUT", "不支持字典展开。")
        key = _literal(key_node)
        if isinstance(key, (dict, list)):
            raise ToolboxError("UNSUPPORTED_INPUT", "仅支持标量字典键。")
        if key in result:
            raise ToolboxError("DUPLICATE_KEY", "字典存在相同或等价键；已拒绝覆盖。")
        result[key] = _literal(value_node)
    return result


def format_python_dict(request: IndentedInput, limits: Limits) -> FormatResult:
    source = request.text.strip()
    check_brackets(source, limits, python_literal=True)
    try:
        root = ast.parse(source, mode="eval")
    except (SyntaxError, ValueError, RecursionError):
        raise ToolboxError("INVALID_INPUT", "Python 字面量语法无效。") from None
    if sum(1 for _ in ast.walk(root)) > limits.max_nodes:
        raise ToolboxError("NODE_LIMIT", "语法节点超过上限。")
    if not isinstance(root.body, ast.Dict):
        raise ToolboxError("UNSUPPORTED_INPUT", "顶层必须是 dict 字面量。")
    value = _literal(root.body)
    _check_nodes(value, limits)
    return FormatResult(
        format="python-dict",
        text=render_tree(value, request.indent, limits, python=True),
        warnings=[
            WarningItem(
                code="LEXICAL_NORMALIZATION", message="保留类型和键顺序；引号及数字写法可能规范化。"
            )
        ],
    )
