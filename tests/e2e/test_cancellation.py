import json
import os
import select
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _send(process, message):
    process.stdin.write(json.dumps(message) + "\n")
    process.stdin.flush()


def _receive(process, expected_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        ready, _, _ = select.select([process.stdout], [], [], 0.1)
        if ready:
            line = process.stdout.readline()
            assert line
            message = json.loads(line)
            if message.get("id") == expected_id:
                return message
    raise AssertionError("MCP response timed out")


def _initialize(process):
    _send(
        process,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "cancellation-test", "version": "1"},
            },
        },
    )
    _receive(process, 1)
    _send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})


def _stop(process):
    process.stdin.close()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    process.stdout.close()


def test_mcp_cancellation_reaps_actual_worker_and_service_remains_usable():
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "main.py"), "--stdio"],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    worker_pid = None
    try:
        _initialize(process)
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "format_javascript",
                    "arguments": {
                        "request": {"text": "const x=[" + "1," * 4000 + "0];"},
                    },
                },
            },
        )
        children = Path(f"/proc/{process.pid}/task/{process.pid}/children")
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            pids = children.read_text().split()
            if pids:
                worker_pid = int(pids[0])
                break
            time.sleep(0.002)
        assert worker_pid is not None, "Expected a real worker before cancellation"
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "method": "notifications/cancelled",
                "params": {"requestId": 2, "reason": "test cancellation"},
            },
        )
        deadline = time.monotonic() + 5
        while Path(f"/proc/{worker_pid}").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not Path(f"/proc/{worker_pid}").exists(), "Cancelled worker was not reaped"
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "format_text",
                    "arguments": {"request": {"text": "still usable"}},
                },
            },
        )
        assert _receive(process, 3)["result"]["structuredContent"]["text"] == "still usable"
    finally:
        _stop(process)
    assert process.returncode == 0


def test_mcp_worker_timeout_is_a_tool_error():
    environment = {**os.environ, "TOOLBOX_TIMEOUT_SECONDS": "0.001"}
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "main.py"), "--stdio"],
        cwd=ROOT,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )
    try:
        _initialize(process)
        _send(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "format_text",
                    "arguments": {"request": {"text": "x"}},
                },
            },
        )
        result = _receive(process, 2)["result"]
        assert result["isError"] is True
        assert "TIMEOUT" in result["content"][0]["text"]
    finally:
        _stop(process)
    assert process.returncode == 0
