"""Duplicates, encoding, whitespace and default resource boundaries."""


def formatting_cases(case):
    cases = []
    for index, text in enumerate(["null", "true", '"中文"', "[]", "{}", "-0", "1e999"]):
        cases.append(
            case(f"JSON/标量/{index}", "format_json", {"text": text}, expected={"text": text})
        )
    number = "9007199254740993123456789"
    cases.append(
        case(
            "JSON/数字精度",
            "format_json",
            {"text": '{"n":' + number + ',"f":0.123456789012345678901}', "mode": "compact"},
            contains=(number, "0.123456789012345678901"),
        )
    )
    for index, text in enumerate(['{"a":{"x":1,"x":2}}', '{"a":1,"\\u0061":2}']):
        cases.append(case(f"JSON/重复键/{index}", "format_json", {"text": text}, "DUPLICATE_KEY"))
    for index, text in enumerate(["NaN", "Infinity", "[1,]", "", "{'x':1}", '"\\ud800"']):
        cases.append(case(f"JSON/非法/{index}", "format_json", {"text": text}, "INVALID_INPUT"))
    cases.append(
        case(
            "JSON/节点上限",
            "format_json",
            {"text": "[" + ",".join(["0"] * 10001) + "]"},
            "NODE_LIMIT",
        )
    )
    for index, text in enumerate(["{1:'x',True:'y'}", "{1:'x',1.0:'y'}", "{'a':1,'a':2}"]):
        cases.append(
            case(f"dict/等价键/{index}", "format_python_dict", {"text": text}, "DUPLICATE_KEY")
        )
    for index, text in enumerate(
        [
            "dict(a=1)",
            "{'x':(1,2)}",
            "{'x':b'a'}",
            "{'x':{1,2}}",
            "{**{'a':1}}",
            "{'x':1e999}",
            "{'x':[x for x in range(3)]}",
        ]
    ):
        cases.append(
            case(
                f"dict/不支持类型/{index}",
                "format_python_dict",
                {"text": text},
                "UNSUPPORTED_INPUT",
            )
        )
    cases.append(
        case(
            "dict/嵌套中文与标量",
            "format_python_dict",
            {"text": "{1:['中文',True,None,-2.5],'b':{False:2}}"},
            contains=("中文", "True", "None", "-2.5", "False"),
        )
    )
    cases.append(
        case(
            "Header/重复大小写冒号空值",
            "format_headers",
            {"text": "X-A: first:more\r\nx-a: second\r\nEmpty:\r\n", "line_ending": "crlf"},
            expected={
                "items.0.value": "first:more",
                "items.1.name": "x-a",
                "items.2.value": "",
                "text": "X-A: first:more\r\nx-a: second\r\nEmpty: ",
            },
        )
    )
    for index, text in enumerate(
        ["X: a\n folded", "X: a\n\nBody: x", "X : a", "GET / HTTP/1.1", "X: a\x00b", "X: a\x7fb"]
    ):
        cases.append(
            case(f"Header/非法/{index}", "format_headers", {"text": text}, "INVALID_INPUT")
        )
    cases.append(
        case(
            "Header/条目上限", "format_headers", {"text": "\n".join(["X: 1"] * 1001)}, "ITEM_LIMIT"
        )
    )
    cases.append(
        case(
            "Cookie/同名与等号",
            "format_cookies",
            {"text": "a=1; a=x=y; empty=", "kind": "cookie"},
            expected={"items.0.name": "a", "items.1.value": "x=y", "items.2.value": ""},
        )
    )
    cookie = "a=1; Expires=Wed, 09 Jun 2027 10:18:14 GMT; HttpOnly\na=2; Path=/; Secure"
    cases.append(
        case(
            "Set-Cookie/Expires逗号",
            "format_cookies",
            {"text": cookie, "kind": "set-cookie"},
            expected={"text": cookie},
        )
    )
    for index, text in enumerate(["a=1\r\nInjected=2", "a=中文", "a=1, b=2", "a=1;", 'a="x;y"']):
        cases.append(
            case(
                f"Cookie/非法/{index}",
                "format_cookies",
                {"text": text, "kind": "cookie"},
                "UNSUPPORTED_INPUT" if index == 2 else "INVALID_INPUT",
            )
        )
    url = "https://example.test/a%2Fb?x=a+b&x=%252F&flag&empty=&=%E4%B8%AD&&#fragment"
    for mode, first in [("literal", "a+b"), ("form", "a b")]:
        cases.append(
            case(
                f"URL/单次解码/{mode}",
                "format_url",
                {"text": url, "query_mode": mode},
                expected={
                    "text": url,
                    "items.0.value": first,
                    "items.1.value": "%2F",
                    "items.2.has_equals": False,
                    "items.3.has_equals": True,
                    "items.4.value": "中",
                },
            )
        )
    for index, text in enumerate(
        [
            "https://example.test/?a=%",
            "https://example.test/?a=%0G",
            "https://example.test:99999/",
            "https://example.test/\n",
            "/relative",
            "file:///etc/passwd",
        ]
    ):
        cases.append(
            case(
                f"URL/非法/{index}",
                "format_url",
                {"text": text, "query_mode": "literal"},
                "INVALID_INPUT",
            )
        )
    for index, (text, options, expected) in enumerate(
        [
            ("", {}, ""),
            (" a \r\n\r\nb\r", {}, " a \n\nb\n"),
            (" a \n", {"strip_trailing_spaces": True, "line_ending": "crlf"}, " a\r\n"),
            ("@/offline/sample $(echo ignored)", {}, "@/offline/sample $(echo ignored)"),
        ]
    ):
        cases.append(
            case(
                f"文本/空白与字面量/{index}",
                "format_text",
                {"text": text, **options},
                expected={"text": expected},
            )
        )
    for tool in ("format_javascript", "format_html"):
        cases.append(case(f"空结果/{tool}", tool, {"text": ""}, expected={"text": ""}))
    cases.append(
        case(
            "JS/转义与模板",
            "format_javascript",
            {"text": 'const x=`中文 ${1+2}\n  keep`;const y="\\u4e2d";'},
            expected={"warnings.0.code": "FORMATTER_NOT_VALIDATOR"},
            contains=("`中文 ${1+2}\n  keep`", '"\\u4e2d"'),
        )
    )
    cases.append(
        case(
            "HTML/结构排版",
            "format_html",
            {"text": "<div><section><p>中文</p></section></div>"},
            expected={"text": "<div>\n  <section>\n    <p>中文</p>\n  </section>\n</div>"},
        )
    )
    for index, text in enumerate(
        [
            "<p>你好 <span>世界</span> ! &amp;</p>",
            "<div><pre> a\n  b </pre><p>later</p></div>",
            "<textarea>  a <b>\n b &amp; </textarea>",
            '<script>let x="<b>";\n  x++;</script>',
            "<style> p { white-space: pre; } </style>",
        ]
    ):
        cases.append(
            case(f"HTML/空白敏感/{index}", "format_html", {"text": text}, expected={"text": text})
        )
    for index, text in enumerate(
        ["<div><p>x</div>", "<div>", "<div/>", "<p>&amp x;</p>", "<p>2 < 3</p>"]
    ):
        cases.append(
            case(f"HTML/拒绝修复/{index}", "format_html", {"text": text}, "UNSUPPORTED_INPUT")
        )
    return cases
