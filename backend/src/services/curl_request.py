import shlex

from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import WarningItem
from backend.src.schemas.requests import RequestBody, RequestSpec
from backend.src.services.request_common import finish, header, reject

ALIASES = {
    "-X": "--request",
    "-H": "--header",
    "-d": "--data",
    "-b": "--cookie",
    "-A": "--user-agent",
    "-e": "--referer",
}
VALUES = {
    "--request",
    "--header",
    "--data",
    "--data-raw",
    "--data-binary",
    "--url",
    "--cookie",
    "--user-agent",
    "--referer",
}


def normalize_continuations(text):
    output, quote, index = [], None, 0
    while index < len(text):
        char = text[index]
        if char == "\\" and quote != "'" and index + 1 < len(text):
            following = text[index + 1]
            if following != "\n":
                output.extend((char, following))
            index += 2
            continue
        if quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        output.append(char)
        index += 1
    return "".join(output).strip()


def validate_shell(text):
    quote = None
    escaped = False
    for char in text:
        if escaped:
            escaped = False
        elif char == "\\" and quote != "'":
            escaped = True
        elif quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char in ";&|<>()\n\r":
            reject("不支持未加引号的 shell 操作符或多行命令。")


def parse_curl(request, limits):
    if request.mode == "compatible":
        from backend.src.services.curl_compat import parse_compatible_curl

        return parse_compatible_curl(request, limits)
    if request.dialect != "auto" or request.decode_html_entities:
        reject("strict 模式不接受方言适配或 HTML 实体解码。")
    return parse_strict_curl(request, limits)


def parse_strict_curl(request, limits):
    text = request.text
    # Conservative: expansions are rejected even inside quotes; no environment resolution.
    if any(c in text for c in ("$", "`", "\x00")):
        reject("不支持 shell 展开、变量、命令替换或 NUL。")
    normalized = normalize_continuations(text)
    validate_shell(normalized)
    try:
        lexer = shlex.shlex(normalized, posix=True, punctuation_chars=";&|<>()")
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        raise ToolboxError("INVALID_INPUT", "cURL 引号语法无效。") from None
    if len(tokens) > limits.max_nodes:
        raise ToolboxError("NODE_LIMIT", "cURL token 数量超过上限。")
    return parse_curl_tokens(text, tokens, limits)


def parse_curl_tokens(text, tokens, limits):
    if not tokens or tokens.pop(0) != "curl":
        reject("仅支持以 curl 开始的 POSIX 单条命令。")
    spec = RequestSpec(source="curl", original=text, method="GET", url="")
    method = None
    globoff = False
    shorthand = set()
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        option, equal, value = token.partition("=") if token.startswith("--") else (token, "", "")
        if len(option) > 2 and option[:2] in ALIASES:
            option, value, equal = option[:2], option[2:], "="
        option = ALIASES.get(option, option)
        if option in ("--globoff", "-g", "--path-as-is"):
            if equal:
                reject()
            globoff |= option != "--path-as-is"
            continue
        if option in ("--head", "-I"):
            reject("HEAD 的响应处理选项不在首批转换范围；请使用 -X HEAD。")
        if option in VALUES:
            if not equal:
                if index == len(tokens):
                    raise ToolboxError("INVALID_INPUT", "cURL 参数缺少值。")
                value = tokens[index]
                index += 1
            if option == "--request":
                method = value
            elif option == "--url":
                if spec.url:
                    reject("不支持多个 URL。")
                spec.url = value
            elif option == "--header":
                name, colon, content = value.partition(":")
                if not colon:
                    if value.endswith(";"):
                        spec.headers.append(header(value[:-1], ""))
                    else:
                        reject("Header 缺少冒号或空头分号。")
                else:
                    if content and not content.strip():
                        reject("空白 Header 值含糊，请使用明确空头或抑制语法。")
                    field = header(name, content.lstrip(" \t"))
                    if not content:
                        field.value = None
                    spec.headers.append(field)
            elif option in ("--cookie", "--user-agent", "--referer"):
                if option in shorthand:
                    reject("不支持重复 Cookie/User-Agent/Referer 简写参数。")
                shorthand.add(option)
                if option == "--referer" and value.endswith(";auto"):
                    reject("不支持 Referer auto 模式。")
                if option == "--cookie" and "=" not in value:
                    reject("不支持 Cookie 文件参数。")
                name = {"--cookie": "Cookie", "--user-agent": "User-Agent", "--referer": "Referer"}[
                    option
                ]
                spec.headers.append(header(name, value))
            else:
                if spec.body.kind != "none":
                    reject("首批不支持多个 data 参数的拼接。")
                file = value.startswith("@") and option != "--data-raw"
                spec.body = RequestBody(
                    kind="file_reference" if file else "text",
                    value=value[1:] if file else value,
                    option=option,
                )
        elif token.startswith("-") or token in (";", "&&", "|", ">", "<", "(", ")"):
            reject()
        else:
            if spec.url:
                reject("不支持多条命令或多个 URL。")
            spec.url = token
    if not globoff and any(c in spec.url for c in "{}[]"):
        reject("URL glob 语法须显式 --globoff。")
    spec.method = method or ("POST" if spec.body.kind != "none" else "GET")
    if spec.body.kind != "none" and not any(h.name.lower() == "content-type" for h in spec.headers):
        spec.headers.append(header("Content-Type", "application/x-www-form-urlencoded"))
    result = finish(spec, limits)
    result.warnings.append(
        WarningItem(
            code="SHELL_LITERAL",
            message="参数按字面量处理，不解析 shell 通配符、波浪号或本机 cURL 配置。",
        )
    )
    return result
