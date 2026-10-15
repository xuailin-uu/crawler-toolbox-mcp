import asyncio
import logging

import pytest

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline


def call(text, operation="convert_request", limits=None, **options):
    if operation == "convert_request":
        options = {"source": "curl", "target": "requests", **options}
    payload = INPUT_MODELS[operation](text=text, **options)
    return process_offline(operation, payload, limits or Limits())


@pytest.mark.parametrize(
    "option",
    [
        "-L",
        "--location",
        "--compressed",
        "-k",
        "--insecure",
        "-sS",
        "-v",
        "--connect-timeout 10",
        "--max-time=20",
        "-m20",
        "-x http://proxy.test:9000",
        "--cacert @missing.pem",
        "--cert missing.pem",
        "-o result.json",
        "-D headers.txt",
        "--retry 3",
        "--http2",
        "-4",
        "--no-location",
        "--stderr errors.log",
    ],
)
def test_ancillary_option_filter_preserves_request(option):
    text = (
        f"curl {option} 'https://example.test/?x=1&x=&flag' "
        "-XPOST -H 'X: a:b=c' -d '{\"中文\":1}'"
    )
    result = call(text)
    assert result.mode == "compatible" and result.filtered_options
    assert result.spec.original == text
    assert result.spec.method == "POST" and result.spec.url.endswith("?x=1&x=&flag")
    assert result.spec.body.value == '{"中文":1}' and result.spec.headers[0].value == "a:b=c"
    assert "CURL_OPTIONS_FILTERED" in {w.code for w in result.warnings}
    assert "result.json" not in (result.text or "")


@pytest.mark.parametrize("continuation", ["^\n", "^\\\n", "^\r\n", "`\n", "\\\n", "\\\r\n"])
def test_native_multiline_curl(continuation):
    text = "curl.exe -L -X POST 'https://example.test/?x=%2f&x=a+b' " + continuation
    text += (
        "-H 'Content-Type: application/json' "
        + continuation
        + '--data-raw \'{"logisticsType":["0"],}\''
    )
    result = call(text)
    assert result.spec.original == text and result.filtered_options == ["--location"]
    assert result.spec.body.value == '{"logisticsType":["0"],}'  # No JSON repair.
    assert result.spec.url == "https://example.test/?x=%2f&x=a+b"
    reverse = call(result.text, source="requests", target="curl")
    parsed = call(reverse.text, operation="parse_curl")
    assert parsed.spec.method == "POST" and parsed.spec.body.value == result.spec.body.value
    assert parsed.spec.headers == result.spec.headers


def test_cmd_caret_quotes_and_json():
    text = r'curl ^"https://example.test/^" -H ^"X: one^" --data-raw ^"{^\^"a^\^":^\^"b^\^"}^"'
    result = call(text)
    assert result.spec.body.value == '{"a":"b"}' and result.spec.headers[0].value == "one"


def test_powershell_literals_escaped_quotes_and_apostrophes():
    text = "curl.exe \"https://example.test/\" --data-raw 'it''s $literal'"
    assert call(text, dialect="powershell").spec.body.value == "it's $literal"
    assert (
        call('curl "https://example.test/" -d "a`"b"', dialect="powershell").spec.body.value
        == 'a"b'
    )


def test_posix_double_quotes_preserve_non_special_backslashes():
    assert call(r'curl https://example.test/ -d "a\qb"').spec.body.value == r"a\qb"
    assert (
        call(r"curl https://example.test/ -d 'price $5 `literal`'").spec.body.value
        == "price $5 `literal`"
    )


@pytest.mark.parametrize(
    "literal,expected",
    [
        (r"$'one\ntwo'", "one\ntwo"),
        (r"$'a\'b'", "a'b"),
        (r"$'\xE4\xB8\xAD'", "中"),
        (r"$'\u4e2d'", "中"),
        (r"$'\101'", "A"),
    ],
)
def test_ansi_c_static_literals(literal, expected):
    assert call("curl https://example.test/ --data-raw " + literal).spec.body.value == expected


@pytest.mark.parametrize("literal", [r"$'\xff'", r"$'\0'", r"$'\uD800'", r"$'\cA'"])
def test_ansi_c_unrepresentable_bytes_rejected(literal):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("curl https://example.test/ --data-raw " + literal)


def test_html_entities_are_explicit_and_single_pass():
    text = r"curl -L 'https\://example.test/?x=a&amp;b=2' -d '&#x20;&amp;lt;'"
    plain = call(text)
    assert plain.spec.body.value == "&#x20;&amp;lt;" and "&amp;" in plain.spec.url
    decoded = call(text, decode_html_entities=True)
    assert decoded.spec.body.value == " &lt;" and decoded.spec.url.endswith("?x=a&b=2")
    assert "HTML_ENTITIES_DECODED" in {w.code for w in decoded.warnings}


@pytest.mark.parametrize(
    "options,body",
    [
        ("-d a=1 -d a=2", "a=1&a=2"),
        ("--data-raw '' --data x", "&x"),
        ("--data-urlencode 'x=a+b c' --data-urlencode '=中文'", "x=a%2Bb%20c&%E4%B8%AD%E6%96%87"),
        ("--data-binary a --data-binary b", "ab"),
        ("--json '{\"a\":' --json '1}'", '{"a":1}'),
    ],
)
def test_data_extensions(options, body):
    assert call("curl https://example.test/ " + options).spec.body.value == body


def test_get_head_and_json_headers():
    result = call("curl -G 'https://example.test/?x=%2f#end' --data-urlencode 'x=a b'")
    assert result.spec.method == "GET" and result.spec.body.kind == "none"
    assert result.spec.url == "https://example.test/?x=%2f&x=a%20b#end"
    assert call("curl -I https://example.test/").spec.method == "HEAD"
    result = call("curl https://example.test/ --json '{invalid}' -H 'Accept: custom'")
    assert [(h.name, h.value) for h in result.spec.headers] == [
        ("Accept", "custom"),
        ("Content-Type", "application/json"),
    ]


def test_authentication_is_preserved_and_never_downgraded():
    basic = call("curl -u public:fixture https://example.test/")
    assert basic.spec.headers[0].value == "Basic cHVibGljOmZpeHR1cmU="
    bearer = call("curl --oauth2-bearer public-fixture https://example.test/")
    assert bearer.spec.headers[0].value == "Bearer public-fixture"
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call("curl -u public:fixture --digest https://example.test/")


@pytest.mark.parametrize(
    "suffix",
    [
        "--unknown value",
        "--unknown=value",
        "--max-time",
        "--location=1",
        "--form a=1",
        "--upload-file @missing",
        "--next https://other.test/",
        "--request-target /other",
        "--variable value",
        "--data-urlencode name@missing",
        "--data @missing --data second",
        "--json @missing",
        "-G --data @missing",
        "--data-binary x --data y",
        "-I --data x",
        "-u public",
        "--data x --json '{}'",
        "https://other.test/",
    ],
)
def test_no_unsafe_core_or_unknown_arity_filter(suffix):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT|INVALID_INPUT"):
        call("curl https://example.test/ " + suffix)


@pytest.mark.parametrize(
    "text",
    [
        "curl https://example.test/; touch sentinel",
        "curl https://example.test/ | sh",
        "curl https://example.test/ > output",
        "curl $URL",
        'curl "$(touch sentinel)"',
        'curl "`touch sentinel`"',
        'curl ^\n "%HOST%"',
        'curl ^\n "!HOST!"',
    ],
)
def test_shell_never_executes_or_resolves(text, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call(text)
    assert not list(tmp_path.iterdir())


def test_file_reference_preserved_without_reads(tmp_path):
    missing = tmp_path / "missing"
    parsed = call(f"curl -L https://example.test/ --data @{missing}", operation="parse_curl")
    assert parsed.spec.body.kind == "file_reference" and parsed.spec.body.option == "--data"
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        call(parsed.spec.original)
    assert not missing.exists()


def test_limits_and_strict_mode():
    for code, limits, text in [
        ("NODE_LIMIT", Limits(max_nodes=3), "curl -sSLvk https://example.test/"),
        ("ITEM_LIMIT", Limits(max_items=1), "curl -L -k https://example.test/"),
        ("INPUT_LIMIT", Limits(max_input_bytes=10), "curl -L https://example.test/"),
        ("OUTPUT_LIMIT", Limits(max_output_bytes=10), "curl -L https://example.test/"),
    ]:
        with pytest.raises(ToolboxError, match=code):
            call(text, limits=limits)
    for extra in ({}, {"dialect": "cmd"}, {"decode_html_entities": True}):
        with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
            call("curl -L https://example.test/", mode="strict", **extra)


def test_worker_success_failure_and_safe_logs(caplog):
    caplog.set_level(logging.INFO)

    async def exercise():
        runner = FormattingRunner(Limits())
        text = (
            "curl -L --proxy http://private-proxy-marker.test https://example.test/ "
            "-H 'X: private-request-marker'"
        )
        payload = INPUT_MODELS["convert_request"](text=text, source="curl", target="requests")
        result = await runner.run("convert_request", payload)
        assert result.filtered_options == ["--location", "--proxy"]
        assert "private-proxy-marker" not in result.text
        failed = payload.model_copy(
            update={"text": "curl --unknown private-request-marker https://example.test/"}
        )
        with pytest.raises(ToolboxError) as error:
            await runner.run("convert_request", failed)
        assert "private-" not in str(error.value)

    asyncio.run(exercise())
    assert "private-request-marker" not in caplog.text and "private-proxy-marker" not in caplog.text
