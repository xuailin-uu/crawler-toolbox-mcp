import asyncio
import json
import select
import subprocess
import sys
from pathlib import Path

from scripts.mcp_smoke import FAILURES, SAMPLES, smoke

ROOT = Path(__file__).resolve().parents[2]


def test_official_client_discovery_schema_success_errors():
    result = asyncio.run(smoke(verbose=False))
    assert result["discovered"] == result["successful_calls"] == len(SAMPLES) == 29
    assert result["expected_errors"] == len(FAILURES) == 38


def test_stdout_contains_only_protocol_json():
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "main.py"), "--stdio"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )

    def send(message):
        process.stdin.write(json.dumps(message) + "\n")
        process.stdin.flush()

    def receive(expected_id):
        while True:
            ready, _, _ = select.select([process.stdout], [], [], 15)
            assert ready, "MCP response timed out"
            line = process.stdout.readline()
            assert line, "Server exited before replying"
            message = json.loads(line)  # Any ordinary startup print fails this assertion.
            assert message["jsonrpc"] == "2.0"
            if message.get("id") == expected_id:
                return message

    try:
        send(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "raw-stdio-test", "version": "1"},
                },
            }
        )
        assert "serverInfo" in receive(1)["result"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert len(receive(2)["result"]["tools"]) == len(SAMPLES)
        send(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "format_json",
                    "arguments": {"request": {"text": "{}"}},
                },
            }
        )
        assert receive(3)["result"]["structuredContent"]["text"] == "{}"
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()
    assert process.returncode == 0
