import ast
import json

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits, load_limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.formatting import format_offline


def call(name, text, limits=None, **options):
    request = INPUT_MODELS[name](text=text, **options)
    return format_offline(name, request, limits or Limits())


def test_json_preserves_numbers_and_order():
    text = '{"中文":9007199254740993123456789,"decimal":0.123456789012345678901,"x":1e999}'
    result = call("format_json", text)
    assert "9007199254740993123456789" in result.text
    assert "0.123456789012345678901" in result.text
    assert "1e999" in result.text
    assert result.text.index("中文") < result.text.index("decimal")
    assert call("format_json", text, mode="compact").text == text


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"a":{"x":1,"x":2}}', '{"a":1,"\\u0061":2}'])
def test_json_duplicate_rejected(text):
    with pytest.raises(ToolboxError, match="DUPLICATE_KEY"):
        call("format_json", text)


@pytest.mark.parametrize("text", ["NaN", "Infinity", "[1,]", "", "{'x':1}", '"\\ud800"'])
def test_json_invalid(text):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("format_json", text)


@pytest.mark.parametrize("text", ["null", "true", '"中文"', "[]", "{}", "-0"])
def test_json_scalar_and_empty(text):
    result = call("format_json", text)
    assert json.loads(result.text) == json.loads(text)


def test_dict_types_and_order():
    text = "{1: ['中文', True, None, -2.5], 'b': {False: 2}, 'c': +3}"
    result = call("format_python_dict", text)
    assert ast.literal_eval(result.text) == ast.literal_eval(text)
    assert result.text.index("1:") < result.text.index("'b':")


def test_very_large_json_number_and_dict_integer_representation_limit():
    text = '{"large":' + "9" * 5000 + "}"
    assert "9" * 5000 in call("format_json", text).text
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("format_python_dict", "{'large': 0x" + "f" * 4000 + "}")


@pytest.mark.parametrize("operation", ["format_html", "format_javascript"])
def test_empty_markup_is_a_normal_result(operation):
    assert call(operation, "").text == ""


@pytest.mark.parametrize("text", ["{'a':1,'a':2}", "{1:'x',True:'y'}", "{1:'x',1.0:'y'}"])
def test_dict_duplicate_rejected(text):
    with pytest.raises(ToolboxError, match="DUPLICATE_KEY"):
        call("format_python_dict", text)


@pytest.mark.parametrize(
    "text",
    [
        "dict(a=1)",
        "{'x': (1,2)}",
        "{'x': b'a'}",
        "{'x': {1,2}}",
        "{**{'a':1}}",
        "{'x': 1e999}",
        "{'x': [x for x in range(3)]}",
    ],
)
def test_dict_unsupported(text):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("format_python_dict", text)


def test_input_code_and_file_references_are_not_executed(tmp_path):
    marker = tmp_path / "must-not-exist"
    text = "{'x': __import__('pathlib').Path(" + repr(str(marker)) + ").write_text('bad')}"
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("format_python_dict", text)
    assert not marker.exists()
    reference = f"@{marker} $(touch {marker})"
    assert call("format_text", reference).text == reference
    assert not marker.exists()


def test_header_duplicates_colons_empty_and_case():
    result = call("format_headers", "X-A: first:more\r\nx-a: second\r\nEmpty:\r\n")
    assert result.items == [
        {"name": "X-A", "value": "first:more"},
        {"name": "x-a", "value": "second"},
        {"name": "Empty", "value": ""},
    ]
    assert call("format_headers", result.text, line_ending="crlf").text.count("\r\n") == 2


@pytest.mark.parametrize(
    "text",
    [
        "X: a\rb",
        "X: a\n folded",
        "X: a\n\nBody: x",
        "X : a",
        "GET / HTTP/1.1",
        "X: a\x00b",
        "X: a\x7fb",
    ],
)
def test_header_injection_or_unsupported(text):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("format_headers", text)


def test_cookie_duplicates_and_equals():
    result = call("format_cookies", "a=1; a=x=y; empty=", kind="cookie")
    assert [row["name"] for row in result.items] == ["a", "a", "empty"]
    assert result.items[1]["value"] == "x=y"


def test_set_cookie_expires_and_same_names():
    text = "a=1; Expires=Wed, 09 Jun 2027 10:18:14 GMT; HttpOnly\na=2; Path=/; Secure"
    result = call("format_cookies", text, kind="set-cookie")
    assert result.text == text
    assert result.items[1]["value"] == "Wed, 09 Jun 2027 10:18:14 GMT"
    assert [row["value"] for row in result.items if row["name"] == "a"] == ["1", "2"]


@pytest.mark.parametrize("text", ["a=1\r\nInjected=2", "a=中文", "a=1, b=2", "a=1;", 'a="x;y"'])
def test_cookie_invalid_or_combined(text):
    with pytest.raises(ToolboxError):
        call("format_cookies", text, kind="cookie")


def test_url_raw_duplicates_empty_single_decode():
    text = "https://example.test/a%2Fb?x=a+b&x=%252F&flag&empty=&=%E4%B8%AD&&#fragment"
    result = call("format_url", text, query_mode="literal")
    assert result.text == text
    assert [row["value"] for row in result.items][:2] == ["a+b", "%2F"]
    assert result.items[2]["has_equals"] is False
    assert result.items[3]["has_equals"] is True
    assert result.items[4]["value"] == "中"
    assert len(result.items) == 7
    assert call("format_url", text, query_mode="form").items[0]["value"] == "a b"


@pytest.mark.parametrize(
    "text",
    [
        "https://example.test/?a=%",
        "https://example.test/?a=%FF",
        "https://example.test/?a=%0G",
        "https://example.test:99999/",
        "https://example.test/\n",
        "/relative",
        "file:///etc/passwd",
    ],
)
def test_url_invalid(text):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("format_url", text, query_mode="literal")


def test_text_empty_and_whitespace():
    assert call("format_text", "").text == ""
    assert call("format_text", " a \r\n\r\nb\r").text == " a \n\nb\n"
    assert (
        call("format_text", " a \n", strip_trailing_spaces=True, line_ending="crlf").text
        == " a\r\n"
    )


def test_javascript_preserves_template_unicode_and_escapes(tmp_path):
    marker = tmp_path / "marker"
    text = f'const x=`中文  ${{1+2}}\n  keep`;const y="\\u4e2d";fetch("{marker}");'
    result = call("format_javascript", text)
    assert "`中文  ${1+2}\n  keep`" in result.text
    assert '"\\u4e2d"' in result.text
    assert not marker.exists()
    assert result.warnings[0].code == "FORMATTER_NOT_VALIDATOR"


def test_javascript_keeps_packed_code_as_source():
    text = "eval(function(p,a,c,k,e,r){return p;}('0(1);',2,2,'alert|1'.split('|'),0,{}));"
    result = call("format_javascript", text)
    assert "eval(function" in result.text
    assert "'alert|1'" in result.text
    assert "'0(1);'" in result.text


def test_javascript_limits_ignore_literal_brackets():
    assert call("format_javascript", 'const x="{{{{";', limits=Limits(max_depth=1)).text
    with pytest.raises(ToolboxError, match="DEPTH_LIMIT"):
        call("format_javascript", "f((1));", limits=Limits(max_depth=1))
    with pytest.raises(ToolboxError, match="NODE_LIMIT"):
        call("format_javascript", "let x=1;", limits=Limits(max_nodes=1))


def test_html_formats_structure():
    result = call("format_html", "<div><section><p>中文</p></section></div>")
    assert result.text == "<div>\n  <section>\n    <p>中文</p>\n  </section>\n</div>"


@pytest.mark.parametrize(
    "text",
    [
        "<p>你好 <span>世界</span> ! &amp; &#x4e2d;</p>",
        "<div><pre> a\n  b </pre><p>later</p></div>",
        "<textarea>  a <b>\n b &amp; </textarea>",
        '<script>let x="<b>";\n  x++;</script>',
        "<style> p { white-space: pre; } </style>",
        "<!DOCTYPE html>\r\n<div><p>中文</p></div>",
        '<!-- 注释 -->\n<p a="x &amp; y"> x </p>',
    ],
)
def test_html_preserves_sensitive_subtrees(text):
    assert call("format_html", text).text == text


@pytest.mark.parametrize(
    "text",
    [
        "<div><p>x</div>",
        "<div>",
        "<div/>",
        "<p>&amp x;</p>",
        "<p>2 < 3</p>",
        "<?xml version='1.0'?>",
    ],
)
def test_html_refuses_repairs(text):
    with pytest.raises(ToolboxError):
        call("format_html", text)


@pytest.mark.parametrize(
    "operation,text,options,changes,code",
    [
        ("format_json", "[[]]", {}, {"max_depth": 1}, "DEPTH_LIMIT"),
        ("format_python_dict", "{'x': []}", {}, {"max_depth": 1}, "DEPTH_LIMIT"),
        ("format_html", "<div><p>x</p></div>", {}, {"max_depth": 1}, "DEPTH_LIMIT"),
        ("format_json", "[1,2]", {}, {"max_nodes": 2}, "NODE_LIMIT"),
        ("format_python_dict", "{'x': 1}", {}, {"max_nodes": 2}, "NODE_LIMIT"),
        ("format_html", "<p>x</p>", {}, {"max_nodes": 1}, "NODE_LIMIT"),
        ("format_text", "中文", {}, {"max_input_bytes": 5}, "INPUT_LIMIT"),
        ("format_json", "{}", {}, {"max_output_bytes": 1}, "OUTPUT_LIMIT"),
        ("format_headers", "X: 1\nX: 2", {}, {"max_items": 1}, "ITEM_LIMIT"),
        ("format_cookies", "a=1;b=2", {"kind": "cookie"}, {"max_items": 1}, "ITEM_LIMIT"),
        (
            "format_url",
            "https://example.test/?a&b",
            {"query_mode": "literal"},
            {"max_items": 1},
            "ITEM_LIMIT",
        ),
    ],
)
def test_limits(operation, text, options, changes, code):
    with pytest.raises(ToolboxError, match=code):
        call(operation, text, limits=Limits(**changes), **options)


def test_invalid_options_and_config(monkeypatch):
    with pytest.raises(ValidationError):
        INPUT_MODELS["format_json"](text="{}", indent=True)
    with pytest.raises(ValidationError):
        INPUT_MODELS["format_text"](text="x", unknown=True)
    monkeypatch.setenv("TOOLBOX_MAX_DEPTH", "1")
    assert load_limits().max_depth == 1
    monkeypatch.setenv("TOOLBOX_MAX_DEPTH", "private-invalid-value")
    with pytest.raises(ValueError) as error:
        load_limits()
    assert "private-invalid-value" not in str(error.value)
