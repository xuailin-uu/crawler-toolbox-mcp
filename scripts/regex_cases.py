"""Independent template samples, extraction, captures, replacement and limits."""


def regex_cases(case):
    cases = []
    samples = [
        ("email", "reader@example.test", "not-an-email"),
        ("http_url", "https://example.test/path?q=1", "ftp://example.test"),
        ("ipv4", "192.0.2.1", "256.0.2.1"),
        ("cn_mobile", "13800000000", "12800000000"),
        ("integer", "-42", "1.2"),
        ("decimal", "-12.50", "12."),
        ("date_iso", "2026-10-13", "2026-13-01"),
        ("time_24h", "23:59:59", "24:00:00"),
        ("han", "中文文本", "abc"),
        ("identifier", "item_01", "1item"),
    ]
    for template, valid, invalid in samples:
        for label, text, count in [("匹配", valid, 1), ("不匹配", invalid, 0)]:
            cases.append(
                case(
                    f"正则模板/{template}/{label}",
                    "regex_match",
                    {"template": template, "text": text, "mode": "fullmatch"},
                    expected={"count": count, "matched": bool(count)},
                )
            )
        cases.append(
            case(
                f"正则模板/{template}/空文本",
                "regex_match",
                {"template": template, "text": "", "mode": "fullmatch"},
                expected={"count": 0, "matches": []},
            )
        )
    for mode, count in [("search", 1), ("fullmatch", 0), ("finditer", 2)]:
        cases.append(
            case(
                f"自定义正则/{mode}",
                "regex_match",
                {"pattern": r"[0-9]+", "text": "a12 b34", "mode": mode},
                expected={"count": count},
            )
        )
    cases.append(
        case(
            "正则/中文位置",
            "regex_match",
            {"pattern": "中文", "text": "🙂中文"},
            expected={"matches.0.start": 1, "matches.0.end": 3},
        )
    )
    cases.append(
        case(
            "正则/空表达式",
            "regex_match",
            {"pattern": "", "text": "ab"},
            expected={"count": 3, "matches.0.start": 0, "matches.2.start": 2},
        )
    )
    cases.append(
        case(
            "正则/零宽断言",
            "regex_match",
            {"pattern": "(?=a)", "text": "aaa"},
            expected={"count": 3, "matches.0.text": "", "matches.0.end": 0},
        )
    )
    cases.append(
        case(
            "正则/未参与捕获",
            "regex_match",
            {"pattern": r"(?P<word>\w+)(?:=(\d+))?", "text": "中文"},
            expected={"matches.0.groups": ["中文", None], "matches.0.named_groups.word": "中文"},
        )
    )
    cases.append(
        case(
            "正则/重复捕获",
            "regex_match",
            {"pattern": "(?P<a>[ab])+", "text": "aba"},
            expected={"matches.0.groups": ["a"], "matches.0.captures": [["a", "b", "a"]]},
        )
    )
    cases.append(
        case(
            "正则/重复命名组",
            "regex_match",
            {"pattern": "(?P<a>a)(?P<a>b)", "text": "ab"},
            expected={"matches.0.named_groups.a": "b", "matches.0.captures": [["a", "b"]]},
        )
    )
    for flag, pattern, text, count in [
        ("ignorecase", "abc", "ABC", 1),
        ("multiline", "^a$", "a\nb", 1),
        ("dotall", "a.b", "a\nb", 1),
        ("verbose", "a # comment\n b", "ab", 1),
        ("ascii", r"\w+", "中文", 0),
    ]:
        cases.append(
            case(
                f"正则/flags/{flag}",
                "regex_match",
                {"pattern": pattern, "text": text, "flags": [flag]},
                expected={"count": count},
            )
        )
    cases.append(
        case(
            "正则/引擎扩展",
            "regex_match",
            {"pattern": "(?<=a+)b", "text": "aaab"},
            expected={"count": 1, "matches.0.text": "b"},
        )
    )
    for index, (pattern, code) in enumerate(
        [
            ("(?P<x>", "INVALID_INPUT"),
            ("(?r)a", "UNSUPPORTED_INPUT"),
            ("(?L)a", "UNSUPPORTED_INPUT"),
            (r"(?=ab\K)", "UNSUPPORTED_INPUT"),
        ]
    ):
        cases.append(
            case(
                f"正则/拒绝表达式/{index}", "regex_match", {"pattern": pattern, "text": "ab"}, code
            )
        )
    for index, extra in enumerate(
        [
            {"template": "integer"},
            {"template": "unknown"},
            {"mode": "match"},
            {"flags": ["locale"]},
            {"flags": ["ascii", "ascii"]},
            {"max_matches": 0},
            {"timeout_seconds": 1},
            {"timeout_seconds": 0},
        ]
    ):
        cases.append(
            case(
                f"正则/非法参数/{index}",
                "regex_match",
                {"pattern": "x", "text": "x", **extra},
                "INVALID_INPUT",
            )
        )
    cases.append(case("正则/无表达式", "regex_match", {"text": "x"}, "INVALID_INPUT"))
    cases.append(
        case(
            "正则/恰好匹配上限",
            "regex_match",
            {"pattern": "a", "text": "aa", "max_matches": 2},
            expected={"count": 2},
        )
    )
    cases.append(
        case("正则/节点上限", "regex_match", {"pattern": "(a)+", "text": "a" * 10000}, "NODE_LIMIT")
    )
    cases.append(
        case(
            "正则/完整输出上限",
            "regex_match",
            {"pattern": "(" * 10 + ".*" + ")" * 10, "text": "x" * 60000, "mode": "fullmatch"},
            "OUTPUT_LIMIT",
        )
    )
    cases.append(
        case(
            "正则/表达式长度", "regex_match", {"pattern": "x" * 8193, "text": "x"}, "INVALID_INPUT"
        )
    )
    for label, pattern, text, replacement, expected in [
        ("字面量组引用", "a", "aba", r"\1", r"\1b\1"),
        ("零宽", "", "ab", "#", "#a#b#"),
        ("无匹配", "z", "ab", "#", "ab"),
        ("中文", "中文", "中文和中文", "汉字", "汉字和汉字"),
    ]:
        cases.append(
            case(
                f"正则替换/{label}",
                "regex_replace",
                {"pattern": pattern, "text": text, "replacement": replacement},
                expected={"replaced_text": expected},
            )
        )
    cases.append(
        case(
            "正则替换/完整输入上限",
            "regex_replace",
            {"pattern": "a", "text": "a" * 70000, "replacement": "x" * 70000},
            "INPUT_LIMIT",
        )
    )
    cases.append(
        case(
            "正则替换/超出匹配上限",
            "regex_replace",
            {"pattern": "a", "text": "aaa", "replacement": "x", "max_matches": 2},
            "ITEM_LIMIT",
        )
    )
    return cases
