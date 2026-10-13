import asyncio
import logging
import sys

import pytest

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.formatting import TextInput


def test_worker_success_and_safe_logs(caplog):
    caplog.set_level(logging.INFO)
    result = asyncio.run(
        FormattingRunner(Limits()).run("format_text", TextInput(text="private-test-marker"))
    )
    assert result.text == "private-test-marker"
    assert "private-test-marker" not in caplog.text
    assert "status=OK" in caplog.text


def test_worker_error_is_safe():
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        asyncio.run(FormattingRunner(Limits()).run("unknown", TextInput(text="secret-marker")))


@pytest.fixture
def slow_process(monkeypatch):
    original = asyncio.create_subprocess_exec
    children = []

    async def create(*args, **kwargs):
        # Controlled test fixture; caller data never selects or enters this command.
        child = await original(sys.executable, "-c", "import time; time.sleep(30)", **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(asyncio, "create_subprocess_exec", create)
    return children


def test_timeout_kills_and_reaps_worker(slow_process):
    runner = FormattingRunner(Limits(timeout_seconds=0.05))
    with pytest.raises(ToolboxError, match="TIMEOUT"):
        asyncio.run(runner.run("format_text", TextInput(text="x")))
    assert len(slow_process) == 1
    assert slow_process[0].returncode is not None
    assert not runner.slots.locked()


def test_cancel_kills_worker_and_busy_does_not_queue(slow_process):
    async def exercise():
        runner = FormattingRunner(Limits(max_concurrency=1))
        task = asyncio.create_task(runner.run("format_text", TextInput(text="x")))
        while not slow_process:
            await asyncio.sleep(0.01)
        with pytest.raises(ToolboxError, match="BUSY"):
            await runner.run("format_text", TextInput(text="x"))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert slow_process[0].returncode is not None
        assert not runner.slots.locked()

    asyncio.run(exercise())
