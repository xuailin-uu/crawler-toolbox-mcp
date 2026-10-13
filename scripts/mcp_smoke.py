"""Independent official MCP SDK client, using only public offline examples."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {
    "format_json": {"text": '{"中文":1,"items":[true,null]}'},
    "format_python_dict": {"text": "{'中文': [True, None], 'count': 2}"},
    "format_headers": {"text": "X-Test: one\nX-Test: two\nEmpty:"},
    "format_cookies": {"text": "a=1; a=x=y; empty=", "kind": "cookie"},
    "format_url": {"text": "https://example.test/?a=1&a=2&flag&x=a+b", "query_mode": "literal"},
    "format_text": {"text": "中文\r\n\r\nnext\r\n"},
    "format_javascript": {"text": "function demo(){return `中文 ${1+2}`;}"},
    "format_html": {"text": "<div><section><p>中文</p></section></div>"},
}
FAILURES = [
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
]


async def smoke(*, verbose=True):
    parameters = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "main.py"), "--stdio"], cwd=str(ROOT)
    )
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as stderr:
        async with asyncio.timeout(45), stdio_client(parameters, errlog=stderr) as streams:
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
                    assert tool.annotations.readOnlyHint is True
                    assert tool.annotations.openWorldHint is False
                    Draft202012Validator.check_schema(tool.inputSchema)
                    Draft202012Validator(tool.inputSchema).validate({"request": sample})
                    result = await client.call_tool(name, {"request": sample})
                    assert not result.isError, name
                    Draft202012Validator(tool.outputSchema).validate(result.structuredContent)
                    assert json.loads(result.content[0].text) == result.structuredContent
                    if verbose:
                        print(
                            json.dumps(
                                {
                                    "tool": name,
                                    "text": result.structuredContent["text"],
                                    "items": len(result.structuredContent["items"]),
                                },
                                ensure_ascii=False,
                            )
                        )
                for name, sample, code in FAILURES:
                    result = await client.call_tool(name, {"request": sample})
                    assert result.isError, (name, code)
                    assert code in result.content[0].text, (code, result.content)
                    assert "private-validation-marker" not in result.content[0].text
                await client.send_ping()
        stderr.seek(0)
        diagnostics = stderr.read()
        assert "private-validation-marker" not in diagnostics
        assert "AuthlibDeprecationWarning" not in diagnostics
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
