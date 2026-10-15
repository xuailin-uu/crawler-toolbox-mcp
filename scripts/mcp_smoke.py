"""Independent official MCP SDK client, using only public offline examples."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from scripts.crypto_cases import CRYPTO_FAILURES, CRYPTO_SAMPLES, exercise_crypto, prepare_sample

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {
    "codec_encode": {"value": {"data": "中文", "encoding": "utf-8"}, "format": "base64"},
    "codec_decode": {"data": "5Lit5paH", "format": "base64", "output_encoding": "utf-8"},
    "hash_digest": {"value": {"data": "abc", "encoding": "utf-8"}},
    "hmac_compute": {
        "value": {"data": "Hi There", "encoding": "utf-8"},
        "key": {"data": "0b" * 20, "encoding": "hex"},
    },
    "hmac_verify": {
        "value": {"data": "Hi There", "encoding": "utf-8"},
        "key": {"data": "0b" * 20, "encoding": "hex"},
        "signature": "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7",
    },
    "parse_curl": {"text": "curl 'https://example.test/?a=1&a=2' -H 'X: one'"},
    "parse_requests": {
        "text": "requests.get('https://example.test/', params=[('a', '1'), ('a', '2')])"
    },
    "convert_request": {
        "text": "curl -L --compressed https://example.test/ ^\n--data-raw '中文'",
        "source": "curl",
        "target": "requests",
    },
    "format_json": {"text": '{"中文":1,"items":[true,null]}'},
    "format_python_dict": {"text": "{'中文': [True, None], 'count': 2}"},
    "format_headers": {"text": "X-Test: one\nX-Test: two\nEmpty:"},
    "format_cookies": {"text": "a=1; a=x=y; empty=", "kind": "cookie"},
    "format_url": {"text": "https://example.test/?a=1&a=2&flag&x=a+b", "query_mode": "literal"},
    "format_text": {"text": "中文\r\n\r\nnext\r\n"},
    "format_javascript": {"text": "function demo(){return `中文 ${1+2}`;}"},
    "format_html": {"text": "<div><section><p>中文</p></section></div>"},
    "time_now": {"unit": "nanoseconds"},
    "timestamp_to_datetime": {"timestamp": "-1", "unit": "nanoseconds"},
    "datetime_to_timestamp": {
        "date": "1970-01-01T08:00:00",
        "timezone": "Asia/Shanghai",
        "unit": "seconds",
    },
    "convert_timezone": {"date": "2024-01-01T00:00:00Z", "target_timezone": "Asia/Shanghai"},
    "time_difference": {
        "start": {"date": "1970-01-01T00:00:00Z"},
        "end": {"date": "1970-01-01T00:00:01Z"},
        "unit": "seconds",
    },
    "regex_templates": {},
    "regex_match": {"pattern": r"(?P<key>[a-z]+)=(\d+)", "text": "x=12 y=34"},
    "regex_replace": {"template": "integer", "text": "one 12 two 34", "replacement": "#"},
}
FAILURES = [
    (
        "codec_decode",
        {"data": "Zh==", "format": "base64", "output_encoding": "utf-8"},
        "INVALID_INPUT",
    ),
    (
        "codec_decode",
        {"data": "%FF", "format": "url", "url_mode": "component", "output_encoding": "utf-8"},
        "INVALID_INPUT",
    ),
    (
        "hash_digest",
        {"value": {"data": "abc", "encoding": "utf-8"}, "algorithm": "md5"},
        "UNSUPPORTED_INPUT",
    ),
    (
        "hmac_compute",
        {
            "value": {"data": "private-codec-marker", "encoding": "utf-8"},
            "key": {"data": "private-key-marker", "encoding": "invalid"},
        },
        "INVALID_INPUT",
    ),
    (
        "hmac_compute",
        {"value": {"data": "abc", "encoding": "utf-8"}, "key": {"data": "", "encoding": "hex"}},
        "INVALID_INPUT",
    ),
    (
        "hmac_verify",
        {
            "value": {"data": "abc", "encoding": "utf-8"},
            "key": {"data": "private-key-marker", "encoding": "utf-8"},
            "signature": "private-codec-marker",
        },
        "INVALID_INPUT",
    ),
    (
        "parse_curl",
        {"text": "curl https://example.test/ --unknown private-request-marker"},
        "UNSUPPORTED_INPUT",
    ),
    (
        "parse_requests",
        {"text": "requests.get(open('private-request-marker'))"},
        "UNSUPPORTED_INPUT",
    ),
    (
        "convert_request",
        {
            "text": "curl https://example.test/ -H 'X: 1' -H 'x: 2'",
            "source": "curl",
            "target": "requests",
        },
        "UNSUPPORTED_INPUT",
    ),
    ("format_json", {"text": '{"a":1,"a":2}'}, "DUPLICATE_KEY"),
    ("format_json", {"text": "{"}, "INVALID_INPUT"),
    ("format_json", {"text": "{}", "indent": 0}, "INVALID_INPUT"),
    (
        "format_text",
        {"text": "private-validation-marker", "line_ending": "invalid"},
        "INVALID_INPUT",
    ),
    ("format_headers", {"text": "X: one\rbad"}, "INVALID_INPUT"),
    (
        "format_url",
        {"text": "https://example.test/?x=%FF", "query_mode": "literal"},
        "INVALID_INPUT",
    ),
    ("format_python_dict", {"text": "{'x': __import__('os')}"}, "UNSUPPORTED_INPUT"),
    ("format_json", {"text": "[" * 65 + "0" + "]" * 65}, "DEPTH_LIMIT"),
    ("format_text", {"text": "x" * 131073}, "INPUT_LIMIT"),
    ("time_now", {"unit": "auto"}, "INVALID_INPUT"),
    ("datetime_to_timestamp", {"date": "2024-01-01T00:00:00", "unit": "seconds"}, "INVALID_INPUT"),
    (
        "datetime_to_timestamp",
        {"date": "2024-11-03T01:30:00", "timezone": "America/New_York", "unit": "seconds"},
        "AMBIGUOUS_TIME",
    ),
    (
        "datetime_to_timestamp",
        {"date": "2024-03-10T02:30:00", "timezone": "America/New_York", "unit": "seconds"},
        "NONEXISTENT_TIME",
    ),
    (
        "datetime_to_timestamp",
        {"date": "1970-01-01T00:00:00.000000001Z", "unit": "seconds"},
        "PRECISION_LOSS",
    ),
    ("regex_match", {"pattern": "[", "text": "private-regex-marker"}, "INVALID_INPUT"),
    ("regex_match", {"pattern": "(?V1)a", "text": "private-regex-marker"}, "INVALID_INPUT"),
    ("regex_match", {"pattern": "a", "text": "aaa", "max_matches": 2}, "ITEM_LIMIT"),
    (
        "regex_match",
        {"pattern": "(a+)+$", "text": "a" * 10000 + "!", "timeout_seconds": 0.005},
        "TIMEOUT",
    ),
    (
        "regex_match",
        {"pattern": "private-regex-marker", "text": "x", "mode": "invalid"},
        "INVALID_INPUT",
    ),
]
SAMPLES.update(CRYPTO_SAMPLES)
FAILURES.extend(CRYPTO_FAILURES)


async def smoke(*, verbose=True):
    parameters = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "main.py"), "--stdio"], cwd=str(ROOT)
    )
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stderr:
        async with asyncio.timeout(60), stdio_client(parameters, errlog=stderr) as streams:
            async with ClientSession(*streams) as client:
                initialized = await client.initialize()
                listed = await client.list_tools()
                assert listed.nextCursor is None
                tools = {tool.name: tool for tool in listed.tools}
                assert set(tools) == set(SAMPLES)
                assert initialized.capabilities.tools is not None
                for name, sample in SAMPLES.items():
                    tool = tools[name]
                    assert tool.outputSchema is not None
                    assert tool.annotations.readOnlyHint is (
                        name not in ("generate_key", "aes_gcm_encrypt")
                    )
                    assert tool.annotations.openWorldHint is False
                    Draft202012Validator.check_schema(tool.inputSchema)
                    Draft202012Validator(tool.inputSchema).validate({"request": sample})
                    sample = await prepare_sample(client.call_tool, name, sample)
                    result = await client.call_tool(name, {"request": sample})
                    assert not result.isError, name
                    Draft202012Validator(tool.outputSchema).validate(result.structuredContent)
                    assert json.loads(result.content[0].text) == result.structuredContent
                    if verbose:
                        print(
                            json.dumps(
                                {
                                    "tool": name,
                                    "result": {"key": "[redacted]"}
                                    if name == "generate_key"
                                    else result.structuredContent,
                                },
                                ensure_ascii=False,
                            )
                        )
                for name, sample, code in FAILURES:
                    result = await client.call_tool(name, {"request": sample})
                    assert result.isError, (name, code)
                    assert code in result.content[0].text, (code, result.content)
                    assert "private-validation-marker" not in result.content[0].text
                    assert "private-regex-marker" not in result.content[0].text
                    assert "private-request-marker" not in result.content[0].text
                    assert "private-key-marker" not in result.content[0].text
                    assert "private-codec-marker" not in result.content[0].text
                no_match = await client.call_tool(
                    "regex_match", {"request": {"pattern": "z", "text": "a"}}
                )
                assert not no_match.isError and no_match.structuredContent["matched"] is False
                private_hmac = await client.call_tool(
                    "hmac_compute",
                    {
                        "request": {
                            "value": {"data": "private-codec-marker", "encoding": "utf-8"},
                            "key": {"data": "private-key-marker", "encoding": "utf-8"},
                        }
                    },
                )
                assert not private_hmac.isError
                assert "private-key-marker" not in private_hmac.model_dump_json()
                mismatch = await client.call_tool(
                    "hmac_verify",
                    {
                        "request": {
                            **SAMPLES["hmac_verify"],
                            "signature": "00" * 32,
                        }
                    },
                )
                assert not mismatch.isError and mismatch.structuredContent["verified"] is False
                assert tools["time_now"].annotations.idempotentHint is False
                generated_keys = await exercise_crypto(client.call_tool, tools)
                await client.send_ping()
        stderr.seek(0)
        diagnostics = stderr.read()
        assert "private-validation-marker" not in diagnostics
        assert "private-regex-marker" not in diagnostics
        assert "private-request-marker" not in diagnostics
        assert "private-key-marker" not in diagnostics
        assert "private-codec-marker" not in diagnostics
        assert "AuthlibDeprecationWarning" not in diagnostics
        assert "private-crypto-marker" not in diagnostics
        assert "private-aad-marker" not in diagnostics
        assert all(key not in diagnostics for key in generated_keys)
        summary = {
            "discovered": len(SAMPLES),
            "successful_calls": len(SAMPLES),
            "expected_errors": len(FAILURES),
            "sdk": "mcp",
            "transport": "stdio",
            "server_version": initialized.serverInfo.version,
        }
        if verbose:
            print(json.dumps(summary, ensure_ascii=False))
        return summary


if __name__ == "__main__":
    asyncio.run(smoke())
