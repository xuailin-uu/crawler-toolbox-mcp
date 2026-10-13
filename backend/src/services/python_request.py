import ast
import json
from urllib.parse import urlencode

from backend.src.core.errors import ToolboxError
from backend.src.schemas.requests import RequestBody, RequestSpec
from backend.src.services.request_common import finish, header, reject
from backend.src.utils.bounds import check_brackets, utf8_size


def literal(node, variables):
    if isinstance(node, ast.Name) and node.id in variables:
        return variables[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (
        str,
        bytes,
        int,
        float,
        bool,
        type(None),
    ):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = literal(node.operand, variables)
        if type(value) not in (int, float):
            reject()
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [literal(v, variables) for v in node.elts]
    if isinstance(node, ast.Dict):
        result = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                reject()
            key = literal(key, variables)
            if not isinstance(key, str):
                reject("映射只支持字符串键。")
            if key in result:
                raise ToolboxError("DUPLICATE_KEY", "Python 映射包含重复键。")
            result[key] = literal(value, variables)
        return result
    reject("仅支持字面量及此前赋值的字面量变量。")


def string(value):
    if not isinstance(value, str):
        reject("此字段要求字符串字面量。")
    return value


def pairs(value, limits):
    rows = list(value.items()) if isinstance(value, dict) else value
    if not isinstance(rows, list) or any(
        not isinstance(row, (list, tuple))
        or len(row) != 2
        or not all(isinstance(v, str) for v in row)
        for row in rows
    ):
        reject("params/data 只支持字符串映射或字符串键值对列表。")
    if len(rows) > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "表单字段超过数量上限。")
    return [tuple(row) for row in rows]


def parse_requests(request, limits):
    check_brackets(request.text, limits, python_literal=True)
    try:
        tree = ast.parse(request.text)
    except (SyntaxError, ValueError, RecursionError):
        raise ToolboxError("INVALID_INPUT", "Requests Python 语法无效。") from None
    stack, nodes = [(tree, 0)], 0
    while stack:
        node, depth = stack.pop()
        nodes += 1
        if nodes > limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "Python AST 节点超过上限。")
        if depth > limits.max_depth:
            raise ToolboxError("DEPTH_LIMIT", "Python AST 深度超过上限。")
        stack.extend((child, depth + 1) for child in ast.iter_child_nodes(node))
    kwargs = call_arguments(tree, limits)
    return build_spec(request, kwargs, limits)


def bounded_values(value, limits):
    stack = [(value, 0)]
    nodes = 0
    while stack:
        value, depth = stack.pop()
        nodes += 1
        if nodes > limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "展开后的字面量节点超过上限。")
        if isinstance(value, str):
            utf8_size(value)
        if isinstance(value, (dict, list)):
            if depth >= limits.max_depth:
                raise ToolboxError("DEPTH_LIMIT", "展开后的字面量嵌套超过上限。")
            if isinstance(value, dict):
                for key in value:
                    utf8_size(key)
            values = value.values() if isinstance(value, dict) else value
            stack.extend((child, depth + 1) for child in values)


def call_arguments(tree, limits):
    variables, call = {}, None
    for statement in tree.body:
        if isinstance(statement, ast.Import) and len(statement.names) == 1:
            entry = statement.names[0]
            if entry.name != "requests" or entry.asname:
                reject()
            continue
        value = statement.value if isinstance(statement, (ast.Assign, ast.Expr)) else None
        if isinstance(value, ast.Call):
            if call is not None:
                reject("只支持一次 Requests 调用。")
            if isinstance(statement, ast.Assign) and (
                len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name)
            ):
                reject()
            call = value
        elif isinstance(statement, ast.Assign) and call is None:
            if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
                reject()
            name = statement.targets[0].id
            if name == "requests":
                reject()
            variables[name] = literal(value, variables)
            bounded_values(variables[name], limits)
        else:
            reject()
    if (
        call is None
        or not isinstance(call.func, ast.Attribute)
        or not isinstance(call.func.value, ast.Name)
    ):
        reject()
    if call.func.value.id != "requests" or call.func.attr not in (
        "request",
        "get",
        "post",
        "put",
        "patch",
        "delete",
        "head",
        "options",
    ):
        reject("只支持 requests.request/get/post/put/patch/delete/head/options。")
    kwargs = {}
    for entry in call.keywords:
        if entry.arg is None or entry.arg in kwargs:
            reject()
        kwargs[entry.arg] = literal(entry.value, variables)
    positional = [literal(arg, variables) for arg in call.args]
    names = ["method", "url"] if call.func.attr == "request" else ["url"]
    if len(positional) > len(names):
        reject()
    for name, value in zip(names, positional, strict=False):
        if name in kwargs:
            reject()
        kwargs[name] = value
    if call.func.attr != "request":
        if "method" in kwargs:
            reject()
        kwargs["method"] = call.func.attr.upper()
    if set(kwargs) - {"method", "url", "headers", "params", "data", "json"}:
        reject("此 Requests 参数不在首批支持范围。")
    if "method" not in kwargs or "url" not in kwargs:
        raise ToolboxError("INVALID_INPUT", "Requests 缺少 method 或 URL。")
    for value in kwargs.values():
        bounded_values(value, limits)
    return kwargs


def build_spec(request, kwargs, limits):
    spec = RequestSpec(
        source="requests",
        original=request.text,
        method=string(kwargs["method"]).upper(),
        url=string(kwargs["url"]),
    )
    headers = kwargs.get("headers", {})
    if not isinstance(headers, dict):
        reject("Requests headers 只支持映射。")
    seen = set()
    for name, value in headers.items():
        if name.lower() in seen:
            reject("Requests 头名称大小写冲突。")
        seen.add(name.lower())
        spec.headers.append(header(name, string(value)))
    params = kwargs.get("params")
    if params is not None:
        if "#" in spec.url:
            reject("带 fragment 的 URL 暂不支持追加 params。")
        encoded = urlencode(pairs(params, limits))
        if encoded:
            spec.url += ("&" if "?" in spec.url else "?") + encoded
    if "data" in kwargs and "json" in kwargs:
        reject("不支持同时指定 data 和 json。")
    if "json" in kwargs and kwargs["json"] is not None:
        try:
            body = json.dumps(kwargs["json"], ensure_ascii=True, allow_nan=False)
        except (ValueError, TypeError):
            reject("json 包含非 JSON 类型。")
        spec.body = RequestBody(kind="text", value=body, option="--data-raw")
        if "content-type" not in seen:
            spec.headers.append(header("Content-Type", "application/json"))
    elif kwargs.get("data") is not None:
        data = kwargs["data"]
        if isinstance(data, bytes):
            try:
                data = data.decode("utf-8")
            except UnicodeError:
                reject("首批只支持可无损 UTF-8 解码的 bytes body。")
        if isinstance(data, str):
            spec.body = RequestBody(kind="text", value=data, option="--data-raw")
        else:
            spec.body = RequestBody(
                kind="text", value=urlencode(pairs(data, limits)), option="--data-raw"
            )
            if "content-type" not in seen:
                spec.headers.append(header("Content-Type", "application/x-www-form-urlencoded"))
    return finish(spec, limits)
