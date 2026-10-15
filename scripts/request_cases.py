"""Offline cURL compatibility cases for an independent MCP client."""


def request_cases(Case):
    cases = []
    for name, text, expected in [
        (
            "CMD续行过滤",
            "curl -L -X POST 'https://example.test/' ^\n"
            "-H 'Content-Type: application/json' ^\n-d '{\"logisticsType\":[\"0\"],}'",
            {
                "spec.method": "POST",
                "filtered_options.0": "--location",
                "spec.body.value": '{"logisticsType":["0"],}',
            },
        ),
        (
            "附属选项组合",
            "curl -sSLk --compressed --max-time=5 -x http://proxy.test:8080 -o result.txt https://example.test/",
            {"mode": "compatible", "spec.method": "GET", "filtered_options.2": "--location"},
        ),
        (
            "URL编码正文",
            "curl https://example.test/ --data-urlencode 'x=a+b c'",
            {"spec.body.value": "x=a%2Bb%20c"},
        ),
        (
            "JSON正文",
            "curl https://example.test/ --json '{invalid}'",
            {"spec.body.value": "{invalid}", "spec.headers.0.value": "application/json"},
        ),
        ("HEAD", "curl -I https://example.test/", {"spec.method": "HEAD"}),
        ("重复data", "curl https://example.test/ -d a=1 -d a=2", {"spec.body.value": "a=1&a=2"}),
    ]:
        cases.append(
            Case(
                name,
                "convert_request",
                {"text": text, "source": "curl", "target": "requests"},
                expected=expected,
            )
        )
    for name, text in [
        ("严格模式拒绝", "curl -L https://example.test/"),
        ("未知参数拒绝", "curl --unknown value https://example.test/"),
        ("multipart拒绝", "curl -F a=1 https://example.test/"),
        ("多请求拒绝", "curl https://example.test/ --next https://other.test/"),
    ]:
        payload = {"text": text, "source": "curl", "target": "requests"}
        if name == "严格模式拒绝":
            payload["mode"] = "strict"
        cases.append(Case(name, "convert_request", payload, "UNSUPPORTED_INPUT"))
    return cases
