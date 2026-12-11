import shlex

from backend.src.services.curl_request import parse_curl
from backend.src.services.python_request import parse_requests
from backend.src.services.request_common import reject


def render_curl(spec):
    if spec.body.value is not None and "\x00" in spec.body.value:
        reject("POSIX argv 无法表示含 NUL 的 body。")
    tokens = ["curl", "--globoff", "--path-as-is", "--request", spec.method, "--url", spec.url]
    for field in spec.headers:
        value = (
            f"{field.name}:"
            if field.value is None
            else f"{field.name}: {field.value}"
            if field.value
            else f"{field.name};"
        )
        tokens += ["--header", value]
    if spec.body.kind == "file_reference":
        tokens += [spec.body.option, "@" + spec.body.value]
    elif spec.body.kind == "text":
        tokens += ["--data-raw", spec.body.value]
        # curl adds a form content type by default; suppress when source has no such header.
        if not any(h.name.lower() == "content-type" for h in spec.headers):
            tokens += ["--header", "Content-Type:"]
    return shlex.join(tokens)


def render_requests(spec):
    if spec.body.kind == "file_reference":
        reject("文件引用不能转换为无需读取文件的 Requests 调用。")
    if spec.method != spec.method.upper():
        reject("Requests 会改变非大写方法，不能等价转换。")
    seen = set()
    for field in spec.headers:
        if field.value is None:
            reject("Requests 无法表示 cURL 删除默认头语法。")
        if field.name.lower() in seen:
            reject("Requests headers 映射不能等价表示重复请求头。")
        seen.add(field.name.lower())
    args = [repr(spec.method), repr(spec.url)]
    if spec.headers:
        args.append("headers=" + repr({h.name: h.value for h in spec.headers}))
    if spec.body.kind == "text":
        args.append("data=" + repr(spec.body.value.encode("utf-8")))
    return "import requests\n\nrequests.request(" + ", ".join(args) + ")\n"


def convert_request(request, limits):
    parser = parse_curl if request.source == "curl" else parse_requests
    result = parser(request, limits)
    result.target = request.target
    result.text = (
        render_curl(result.spec) if request.target == "curl" else render_requests(result.spec)
    )
    return result
