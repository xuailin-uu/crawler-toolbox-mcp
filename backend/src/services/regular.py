import time

import regex

from backend.src.core.errors import ToolboxError
from backend.src.schemas.regular import RegexMatch, RegexResult, TemplatesResult
from backend.src.services.regex_templates import TEMPLATES
from backend.src.utils.bounds import utf8_size

FLAGS = {
    "ignorecase": regex.I,
    "multiline": regex.M,
    "dotall": regex.S,
    "verbose": regex.X,
    "ascii": regex.A,
}


def regex_templates(request, limits):
    if len(TEMPLATES) > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "模板数量超过条目上限。")
    return TemplatesResult(templates=list(TEMPLATES))


def _compile(request, limits):
    if request.max_matches > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "请求匹配上限超过服务条目上限。")
    timeout = request.timeout_seconds or limits.regex_timeout_seconds
    if timeout > limits.regex_timeout_seconds:
        raise ToolboxError("INVALID_INPUT", "请求正则超时超过服务引擎超时上限。")
    pattern = request.pattern
    if pattern is None:
        pattern = next(item.pattern for item in TEMPLATES if item.id == request.template)
    flags = regex.VERSION0
    for flag in request.flags:
        flags |= FLAGS[flag]
    try:
        compiled = regex.compile(pattern, flags)
    except (regex.error, ValueError, OverflowError, RecursionError, KeyError):
        # regex 2026.9.29 reports conflicting V0/V1 through an internal KeyError.
        raise ToolboxError("INVALID_INPUT", "正则表达式无效或超出引擎编译范围。") from None
    if compiled.flags & (regex.VERSION1 | regex.REVERSE | regex.LOCALE):
        raise ToolboxError(
            "UNSUPPORTED_INPUT", "固定 VERSION0 正向匹配，不支持 V1、反向或 locale。"
        )
    if compiled.groups > limits.max_nodes:
        raise ToolboxError("NODE_LIMIT", "捕获组数量超过节点上限。")
    return pattern, compiled, timeout


def _matches(request, compiled, timeout, mode):
    if mode == "finditer":
        return compiled.finditer(request.text, timeout=timeout)
    match = getattr(compiled, mode)(request.text, timeout=timeout)
    return () if match is None else (match,)


def _collect(request, limits, mode):
    pattern, compiled, timeout = _compile(request, limits)
    deadline = time.monotonic() + timeout
    matches, nodes, size = [], 0, 0
    try:
        for match in _matches(request, compiled, timeout, mode):
            if time.monotonic() > deadline:
                raise TimeoutError
            if len(matches) >= request.max_matches:
                raise ToolboxError("ITEM_LIMIT", "匹配数量超过上限；未返回部分结果。")
            if match.end() < match.start() or (matches and match.start() < matches[-1].end):
                raise ToolboxError(
                    "UNSUPPORTED_INPUT", "表达式产生反向或交叠位置，不支持此匹配布局。"
                )
            captures = [match.captures(i) for i in range(1, compiled.groups + 1)]
            nodes += 1 + compiled.groups + sum(len(values) for values in captures)
            if nodes > limits.max_nodes:
                raise ToolboxError("NODE_LIMIT", "匹配与捕获数量超过节点上限。")
            item = RegexMatch(
                text=match[0],
                start=match.start(),
                end=match.end(),
                groups=list(match.groups()),
                named_groups=match.groupdict(),
                captures=captures,
            )
            size += utf8_size(item.model_dump_json())
            if size > limits.max_output_bytes:
                raise ToolboxError("OUTPUT_LIMIT", "匹配结果超过输出字节上限。")
            matches.append(item)
    except TimeoutError:
        raise ToolboxError("TIMEOUT", "正则引擎运算超时；未返回部分结果。") from None
    return pattern, matches


def regex_match(request, limits):
    pattern, matches = _collect(request, limits, request.mode)
    return RegexResult(
        pattern=pattern,
        mode=request.mode,
        matched=bool(matches),
        count=len(matches),
        matches=matches,
    )


def regex_replace(request, limits):
    pattern, matches = _collect(request, limits, "finditer")
    pieces, cursor, size = [], 0, 0
    for match in matches:
        fragment = request.text[cursor : match.start]
        size += utf8_size(fragment) + utf8_size(request.replacement)
        if size > limits.max_output_bytes:
            raise ToolboxError("OUTPUT_LIMIT", "替换文本超过输出字节上限。")
        pieces.extend((fragment, request.replacement))
        cursor = match.end
    pieces.append(request.text[cursor:])
    if size + utf8_size(pieces[-1]) > limits.max_output_bytes:
        raise ToolboxError("OUTPUT_LIMIT", "替换文本超过输出字节上限。")
    return RegexResult(
        pattern=pattern,
        mode="replace",
        matched=bool(matches),
        count=len(matches),
        matches=matches,
        replaced_text="".join(pieces),
    )
