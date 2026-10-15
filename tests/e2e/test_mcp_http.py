import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from jsonschema import Draft202012Validator
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from scripts.call_cases import Case, build_cases
from scripts.crypto_cases import exercise_crypto, prepare_sample
from scripts.mcp_smoke import FAILURES, SAMPLES
from scripts.test_call import Client, run_suite

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def http_server(tmp_path_factory):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    log_path = tmp_path_factory.mktemp("http-mcp") / "stderr.log"
    with log_path.open("w") as logs:
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "main.py"), "--port", str(port)],
            cwd=ROOT,
            env={
                **os.environ,
                "TOOLBOX_HTTP_MAX_BODY_BYTES": "1048576",
                "TOOLBOX_HTTP_MAX_CONNECTIONS": "32",
            },
            stdout=subprocess.DEVNULL,
            stderr=logs,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                assert process.poll() is None, "HTTP server exited before readiness"
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.05)
            else:
                raise AssertionError("HTTP server did not start")
            yield f"http://127.0.0.1:{port}/streamable", log_path
        finally:
            process.send_signal(signal.SIGINT)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    assert process.returncode == 0
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0, "Test port still accepting connections"
    assert "private-http-marker" not in log_path.read_text()
    assert "private-validation-marker" not in log_path.read_text()
    assert "private-regex-marker" not in log_path.read_text()
    assert "private-request-marker" not in log_path.read_text()
    assert "private-key-marker" not in log_path.read_text()
    assert "private-codec-marker" not in log_path.read_text()
    assert "private-crypto-marker" not in log_path.read_text()
    assert "private-aad-marker" not in log_path.read_text()


def test_independent_http_client_discovers_and_calls_all_tools(http_server):
    async def exercise():
        async with streamable_http_client(http_server[0]) as (read, write, get_session_id):
            async with ClientSession(read, write) as client:
                await client.initialize()
                listed = await client.list_tools()
                assert listed.nextCursor is None
                tools = {tool.name: tool for tool in listed.tools}
                assert set(tools) == set(SAMPLES)
                assert "compatible" in json.dumps(tools["convert_request"].inputSchema)
                assert tools["time_now"].annotations.idempotentHint is False
                assert get_session_id() is None  # Explicit stateless HTTP; no retained session IDs.
                for name, sample in SAMPLES.items():
                    sample = await prepare_sample(client.call_tool, name, sample)
                    result = await client.call_tool(name, {"request": sample})
                    assert not result.isError
                    Draft202012Validator(tools[name].outputSchema).validate(
                        result.structuredContent
                    )
                for name, sample, code in FAILURES:
                    result = await client.call_tool(name, {"request": sample})
                    assert result.isError
                    assert code in result.content[0].text
                    assert "private-regex-marker" not in result.content[0].text
                result = await client.call_tool(
                    "format_text", {"request": {"text": "private-http-marker"}}
                )
                assert result.structuredContent["text"] == "private-http-marker"
                generated_keys = await exercise_crypto(client.call_tool, tools)
                await client.send_ping()
        assert all(key not in http_server[1].read_text() for key in generated_keys)

    asyncio.run(exercise())


def test_curl_compatibility_over_http_preserves_fields_and_strict_errors(http_server):
    async def exercise():
        async with streamable_http_client(http_server[0]) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                text = (
                    "curl -L -X POST 'https://example.test/?x=%2f&x=a+b' ^\n"
                    "-H 'Content-Type: application/json' ^\n-d '{\"logisticsType\":[\"0\"],}'"
                )
                payload = {"request": {"text": text, "source": "curl", "target": "requests"}}
                result = await client.call_tool("convert_request", payload)
                assert not result.isError
                assert result.structuredContent["spec"]["original"] == text
                assert result.structuredContent["filtered_options"] == ["--location"]
                back = await client.call_tool(
                    "convert_request",
                    {
                        "request": {
                            "text": result.structuredContent["text"],
                            "source": "requests",
                            "target": "curl",
                        }
                    },
                )
                assert not back.isError
                for field in ("method", "url", "headers", "query"):
                    assert (
                        result.structuredContent["spec"][field]
                        == back.structuredContent["spec"][field]
                    )
                strict = await client.call_tool(
                    "convert_request", {"request": {**payload["request"], "mode": "strict"}}
                )
                assert strict.isError and "UNSUPPORTED_INPUT" in strict.content[0].text

    asyncio.run(exercise())


def test_real_http_origin_host_body_and_session_boundaries(http_server):
    url = http_server[0]
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    with httpx.Client(timeout=10) as client:
        assert (
            client.post(
                url, headers={**headers, "Origin": "https://evil.test"}, content="{}"
            ).status_code
            == 403
        )
        assert (
            client.post(url, headers={**headers, "Origin": "null"}, content="{}").status_code == 403
        )
        assert (
            client.post(url, headers={**headers, "Host": "evil.test"}, content="{}").status_code
            == 421
        )
        assert client.post(url, headers=headers, content="x" * 1048577).status_code == 413
        chunks = (b"x" * 65536 for _ in range(17))
        assert client.post(url, headers=headers, content=chunks).status_code == 413
        assert client.get(url.replace("/streamable", "/mcp")).status_code == 404


def test_batch_cli_checks_all_cases_over_real_http(http_server):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/test_call.py"), "--url", http_server[0]],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout[-8000:]
    summary = json.loads(result.stdout.splitlines()[-1].removeprefix("汇总："))
    assert summary["total"] == summary["passed"] == len(build_cases())
    assert summary["failed"] == 0
    assert summary["success_cases"] > 100
    assert summary["expected_error_cases"] > 100


def test_batch_detects_wrong_expectations_and_continues(http_server):
    async def exercise():
        cases = [
            Case("wrong value", "format_text", {"text": "a"}, expected={"text": "b"}),
            Case("wrong expected error", "format_text", {"text": "a"}, error="INVALID_INPUT"),
            Case("later success", "format_text", {"text": "a"}, expected={"text": "a"}),
        ]
        async with Client(http_server[0]) as client:
            summary = await run_suite(client, cases, verbose=False)
        assert summary["passed"] == 1 and summary["failed"] == 2
        assert [failure["case"] for failure in summary["failures"]] == [
            "wrong value",
            "wrong expected error",
        ]

    asyncio.run(exercise())
