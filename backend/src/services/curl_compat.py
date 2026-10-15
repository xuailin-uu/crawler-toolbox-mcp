"""Filter known ancillary options by bundled arity; never guess unknown option values."""

import base64
import json
from importlib.resources import files
from urllib.parse import quote

from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import WarningItem
from backend.src.services.curl_request import VALUES, parse_curl_tokens
from backend.src.services.curl_syntax import prepare_text, tokenize, warning
from backend.src.services.request_common import reject

OPTIONS = json.loads(files("backend.src.services").joinpath("curl_options.json").read_text())[
    "options"
]
CORE = VALUES | {"--globoff", "--path-as-is"}
BLOCKED = {
    "--form",
    "--form-string",
    "--upload-file",
    "--next",
    "--request-target",
    "--variable",
    "--config",
    "--url-query",
    "--range",
    "--time-cond",
    "--etag-compare",
}
DATA = {"--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode", "--json"}


def option_info(name):
    info = OPTIONS.get(name)
    if info is None and name.startswith("--no-"):
        positive = OPTIONS.get("--" + name[5:])
        if positive and not positive["takes_value"]:
            info = {"name": name, "takes_value": False}
    if info is None:
        reject("未知 cURL 选项，无法确定是否携带参数值；请先移除或使用已登记选项。")
    return info


def expand_options(tokens, limits):
    entries, index, positional = [], 0, False
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if token == "--" and not positional:
            positional = True
            continue
        if positional or not token.startswith("-") or token == "-":
            entries.append(("url", token))
            continue
        short = not token.startswith("--")
        remaining = token[1:] if short else token
        while remaining:
            name, equal, value = (
                ("-" + remaining[0], "", remaining[1:]) if short else remaining.partition("=")
            )
            info = option_info(name)
            needs_value = info["takes_value"]
            if not needs_value and equal:
                reject("此 cURL 选项不接受参数值。")
            if needs_value:
                if not equal and not (short and value):
                    if index == len(tokens):
                        raise ToolboxError("INVALID_INPUT", "cURL 参数缺少值。")
                    value = tokens[index]
                    index += 1
                entries.append((info["name"], value))
                remaining = ""
            else:
                entries.append((info["name"], None))
                remaining = remaining[1:] if short else ""
            if len(entries) > limits.max_nodes:
                raise ToolboxError("NODE_LIMIT", "cURL 参数数量超过上限。")
    return entries


def encoded_data(value):
    name, equal, content = value.partition("=")
    if equal:
        return (name + "=" if name else "") + quote(content, safe="")
    if "@" in value:
        reject("data-urlencode 文件引用无法在离线模式还原正文。")
    return quote(value, safe="")


def collect_core(entries):
    core, filtered, parts, data_options, json_mode, get_mode, head_mode = (
        [],
        [],
        [],
        set(),
        False,
        False,
        False,
    )
    urls = []
    for name, value in entries:
        if name == "url" or name == "--url":
            urls.append(value)
        elif name in BLOCKED or name.startswith("--expand-"):
            reject("此选项涉及正文结构、文件上传、多请求或动态输入，不能作为附属功能过滤。")
        elif name in DATA:
            file = value.startswith("@") and name != "--data-raw"
            if name == "--data-urlencode":
                value, file = encoded_data(value), False
            parts.append((value, file))
            data_options.add(name)
            json_mode |= name == "--json"
        elif name in ("--get", "--head"):
            get_mode |= name == "--get"
            head_mode |= name == "--head"
        elif name == "--oauth2-bearer":
            core.extend(("--header", "Authorization: Bearer " + value))
        elif name == "--user":
            if ":" not in value:
                reject("user 缺少显式密码，不能还原交互式认证。")
            auth = base64.b64encode(value.encode("utf-8")).decode("ascii")
            core.extend(("--header", "Authorization: Basic " + auth))
        elif name in CORE:
            core.append(name)
            if value is not None:
                core.append(value)
        else:
            filtered.append(name)
    if len(urls) != 1:
        reject("兼容转换仍要求一个明确 URL，不支持多请求或从配置文件读取 URL。")
    if any(
        name in filtered
        for name in ("--digest", "--anyauth", "--ntlm", "--negotiate", "--aws-sigv4")
    ) and "--user" in dict(entries):
        reject("此认证协议不能用 Basic 头替代。")
    return core, filtered, parts, data_options, json_mode, get_mode, head_mode, urls[0]


def assemble_body(core, parts, options, json_mode, get_mode, head_mode, url):
    if head_mode and parts and not get_mode:
        reject("HEAD 与正文选项冲突。")
    if any(file for _, file in parts):
        if len(parts) > 1 or get_mode or json_mode:
            reject("文件正文无法在离线模式拼接或追加 query。")
        file_option = "--data" if options <= {"--data", "--data-ascii"} else "--data-binary"
        core.extend((file_option, parts[0][0]))
    elif parts:
        if json_mode and options != {"--json"}:
            reject("混合 json 与 data 参数含义不明确。")
        if "--data-binary" in options and options != {"--data-binary"}:
            reject("混合 binary 与其他 data 参数暂不能可靠拼接。")
        separator = "" if json_mode or options == {"--data-binary"} else "&"
        body = separator.join(value for value, _ in parts)
        if get_mode:
            base, marker, fragment = url.partition("#")
            url = (
                base + ("&" if "?" in base else "?") + body + (marker + fragment if marker else "")
            )
        else:
            core.extend(("--data-raw", body))
    if json_mode:
        names = [
            core[i + 1].partition(":")[0].lower()
            for i, token in enumerate(core[:-1])
            if token == "--header"
        ]
        for name in ("Content-Type", "Accept"):
            if name.lower() not in names:
                core.extend(("--header", name + ": application/json"))
    if (get_mode or head_mode) and "--request" not in core:
        core.extend(("--request", "HEAD" if head_mode else "GET"))
    return url


def parse_compatible_curl(request, limits):
    text, dialect, notes = prepare_text(request)
    tokens = tokenize(text, dialect, limits)
    if not tokens or tokens.pop(0).lower() not in ("curl", "curl.exe"):
        reject("仅支持以 curl 或 curl.exe 开始的单条命令。")
    core, filtered, parts, options, json_mode, get_mode, head_mode, url = collect_core(
        expand_options(tokens, limits)
    )
    if url.startswith((r"http\:", r"https\:")):
        url = url.replace(r"\:", ":", 1)
        notes.append(
            warning("URL_SPELLING_ADAPTED", "已修正 URL scheme 的转义冒号；其余 URL 不重建。")
        )
    url = assemble_body(core, parts, options, json_mode, get_mode, head_mode, url)
    result = parse_curl_tokens(request.text, ["curl", *core, "--url", url], limits)
    result.mode = "compatible"
    result.filtered_options = filtered
    if len(result.spec.headers) + len(result.spec.query) + len(filtered) > limits.max_items:
        raise ToolboxError("ITEM_LIMIT", "请求字段与过滤选项数量超过上限。")
    result.warnings.extend(notes)
    if filtered:
        result.warnings.append(
            WarningItem(
                code="CURL_OPTIONS_FILTERED",
                message="附属选项已过滤，仅转换核心请求；重定向、代理、TLS、输出或其他传输行为可能不同。",
            )
        )
    return result
