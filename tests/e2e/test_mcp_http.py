import asyncio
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

from scripts.mcp_smoke import FAILURES, SAMPLES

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


def test_independent_http_client_discovers_and_calls_all_tools(http_server):
    async def exercise():
        async with streamable_http_client(http_server[0]) as (read, write, get_session_id):
            async with ClientSession(read, write) as client:
                await client.initialize()
                listed = await client.list_tools()
                assert listed.nextCursor is None
                tools = {tool.name: tool for tool in listed.tools}
                assert set(tools) == set(SAMPLES)
                assert tools["time_now"].annotations.idempotentHint is False
                assert get_session_id() is None  # Explicit stateless HTTP; no retained session IDs.
                for name, sample in SAMPLES.items():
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
                await client.send_ping()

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
