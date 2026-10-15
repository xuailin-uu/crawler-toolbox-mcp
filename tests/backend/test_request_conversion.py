import pytest

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline


def call(name, limits=None, **kwargs):
    if name in ("parse_curl", "convert_request"):
        kwargs.setdefault("mode", "strict")
    return process_offline(name, INPUT_MODELS[name](**kwargs), limits or Limits())


def convert(text, source="curl", target="requests"):
    return call("convert_request", text=text, source=source, target=target)


def test_curl_duplicate_raw_query_headers_and_body():
    result = call(
        "parse_curl",
        text=(
            "curl 'https://example.test/?a=1&a=&flag&x=a+b&x=%2B' "
            "-H 'X: a:b=c' -H 'X: two' --data-raw '中文'"
        ),
    )
    assert [(h.name, h.value) for h in result.spec.headers[:2]] == [("X", "a:b=c"), ("X", "two")]
    assert [q.value for q in result.spec.query] == ["1", "", None, "a+b", "%2B"]
    assert result.spec.body.value == "中文"
    assert result.spec.method == "POST"


@pytest.mark.parametrize("body", ["", "中文", "a'quote", "@literal", "one\ntwo", "a&b=2"])
def test_supported_roundtrip(body):
    import shlex

    curl = "curl 'https://example.test/?x=%2f' --data-raw " + shlex.quote(body)
    first = convert(curl)
    back = convert(first.text, "requests", "curl")
    parsed = call("parse_curl", text=back.text)
    assert parsed.spec.method == first.spec.method
    assert parsed.spec.url == first.spec.url
    assert parsed.spec.body.value == body
    assert parsed.spec.headers == first.spec.headers


def test_requests_variables_params_form_and_json():
    result = call(
        "parse_requests",
        text=(
            "import requests\nurl='https://example.test/'\n"
            "params=[('x','中文'),('x',''),('y','a+b')]\n"
            "response=requests.post(url, params=params, data=[('a','1'),('a','2')])"
        ),
    )
    assert result.spec.url.endswith("?x=%E4%B8%AD%E6%96%87&x=&y=a%2Bb")
    assert result.spec.body.value == "a=1&a=2"
    result = convert(
        (
            "requests.request('POST', 'https://example.test/', "
            "json={'中文':[True,None,12345678901234567890]})"
        ),
        "requests",
        "curl",
    )
    assert result.spec.headers[0].value == "application/json"
    assert call("parse_curl", text=result.text).spec.body.value == result.spec.body.value


def test_empty_header_and_suppression_are_distinct():
    result = call("parse_curl", text="curl https://example.test/ -H 'Empty;' -H 'User-Agent:'")
    assert [h.value for h in result.spec.headers] == ["", None]
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        convert(result.spec.original)
    result = convert("requests.post('https://example.test/', data='x')", "requests", "curl")
    parsed = call("parse_curl", text=result.text)
    assert parsed.spec.headers[-1].name == "Content-Type"
    assert parsed.spec.headers[-1].value is None


def test_file_reference_never_read(tmp_path):
    missing = tmp_path / "does-not-exist"
    text = f"curl https://example.test/ --data-binary @{missing}"
    result = call("parse_curl", text=text)
    assert result.spec.body.kind == "file_reference"
    assert result.spec.body.value == str(missing)
    assert not missing.exists()
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        convert(text)
    assert "--data-binary" in convert(text, target="curl").text


@pytest.mark.parametrize(
    "text",
    [
        "curl https://example.test/ --compressed",
        "curl https://example.test/ --location",
        "curl https://example.test/; touch sentinel",
        "curl https://example.test/ $(touch sentinel)",
        'curl "$URL"',
        "curl https://example.test/ --data x --data y",
        "curl https://example.test/ https://other.test/",
        "curl https://example.test/ -b cookies.txt",
        "curl https://example.test/{a,b}",
        "curl https://example.test/ -I",
    ],
)
def test_unsupported_curl(text):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("parse_curl", text=text)


@pytest.mark.parametrize(
    "text",
    [
        "requests.get(open('sentinel'))",
        "requests.get(__import__('os').getcwd())",
        "requests.get(f'https://{host}/')",
        "requests.get('https://example.test/', timeout=3)",
        "requests.get('https://example.test/', headers={'X':'1','x':'2'})",
        "requests.get('https://example.test/', **options)",
        "requests.get('https://example.test/')\nrequests.get('https://example.test/')",
        "import os\nrequests.get('https://example.test/')",
        "requests.post('https://example.test/', data='x', json={})",
        "requests.get('https://example.test/', headers={'X':None})",
    ],
)
def test_unsupported_requests(text):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("parse_requests", text=text)


@pytest.mark.parametrize(
    "text",
    [
        "curl https://example.test/ -H 'X: bad\nInjected: yes'",
        "curl ftp://example.test/",
        "curl https://example.test:bad/",
        "curl 'https://example.test/ bad'",
        "curl https://example.test/ --request",
        "curl 'unfinished",
    ],
)
def test_invalid_curl_safe_errors(text):
    with pytest.raises(ToolboxError, match="INVALID_INPUT") as error:
        call("parse_curl", text=text)
    assert text not in str(error.value)


def test_duplicate_mapping_keys():
    with pytest.raises(ToolboxError, match="DUPLICATE_KEY"):
        call(
            "parse_requests", text="requests.get('https://example.test/', params={'a':'1','a':'2'})"
        )


def test_duplicate_headers_cannot_render_requests():
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        convert("curl https://example.test/ -H 'X: 1' -H 'x: 2'")


@pytest.mark.parametrize(
    "code,limits,text",
    [
        ("INPUT_LIMIT", Limits(max_input_bytes=10), "curl https://example.test/"),
        ("NODE_LIMIT", Limits(max_nodes=2), "requests.get('https://example.test/')"),
        (
            "DEPTH_LIMIT",
            Limits(max_depth=2),
            "requests.post('https://example.test/', json=[[[1]]])",
        ),
        ("ITEM_LIMIT", Limits(max_items=1), "requests.get('https://example.test/?x=1&x=2')"),
        ("OUTPUT_LIMIT", Limits(max_output_bytes=10), "requests.get('https://example.test/')"),
    ],
)
def test_limits(code, limits, text):
    name = "parse_curl" if text.startswith("curl") else "parse_requests"
    with pytest.raises(ToolboxError, match=code):
        call(name, limits, text=text)


def test_expanded_variables_depth_is_bounded():
    text = "a=[1]\nb=[a]\nc=[b]\nrequests.post('https://example.test/', json=c)"
    with pytest.raises(ToolboxError, match="DEPTH_LIMIT"):
        call("parse_requests", Limits(max_depth=2), text=text)


def test_form_item_limit_and_signed_json():
    with pytest.raises(ToolboxError, match="ITEM_LIMIT"):
        call(
            "parse_requests",
            Limits(max_items=1),
            text="requests.post('https://example.test/', data=[('a','1'),('a','2')])",
        )
    result = call(
        "parse_requests", text="requests.post('https://example.test/', json={'n':-1,'m':+2})"
    )
    assert result.spec.body.value == '{"n": -1, "m": 2}'


@pytest.mark.parametrize(
    "text",
    [
        "curl https://example.test/ --globoff=bad",
        "curl https://example.test/ -e 'https://other.test/;auto'",
        "curl https://example.test/ -H 'X:   '",
    ],
)
def test_ambiguous_curl_options_rejected(text):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("parse_curl", text=text)


def test_shell_operators_are_not_data_without_quotes():
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("parse_curl", text="curl https://example.test/ --data ;")
    assert call("parse_curl", text="curl https://example.test/ --data ';'").spec.body.value == ";"


@pytest.mark.parametrize(
    "text",
    [
        r"requests.post('https://example.test/', data='\ud800')",
        r"requests.post('https://example.test/', json={'\ud800': 1})",
    ],
)
def test_decoded_invalid_unicode_is_safe_input_error(text):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call("parse_requests", text=text)


def test_ast_depth_limits_unary_chains():
    text = "requests.post('https://example.test/', json=" + "+" * 80 + "1)"
    with pytest.raises(ToolboxError, match="DEPTH_LIMIT"):
        call("parse_requests", text=text)


def test_single_quote_backslash_newline_body_is_preserved():
    result = call("parse_curl", text="curl https://example.test/ --data-raw 'one\\\ntwo'")
    assert result.spec.body.value == "one\\\ntwo"
    assert (
        call("parse_curl", text="curl \\\n https://example.test/").spec.url
        == "https://example.test/"
    )
