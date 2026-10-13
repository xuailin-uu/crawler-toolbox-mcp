import asyncio
import json
import logging
import signal
import sys
import time
from uuid import uuid4

import anyio

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatInput, FormatResult
from backend.src.utils.bounds import check_input

logger = logging.getLogger(__name__)


class FormattingRunner:
    def __init__(self, limits: Limits):
        self.limits = limits
        self.slots = asyncio.Semaphore(limits.max_concurrency)

    async def run(self, operation: str, request: FormatInput) -> FormatResult:
        request_id = uuid4().hex
        start = time.monotonic()
        status = "OK"
        try:
            check_input(request.text, self.limits)
            if self.slots.locked():
                raise ToolboxError("BUSY", "并发已满；请稍后重试。")
            async with self.slots:
                return await self._execute(operation, request)
        except ToolboxError as error:
            status = error.code
            raise
        except asyncio.CancelledError:
            status = "CANCELLED"
            raise
        except Exception:
            status = "INTERNAL_ERROR"
            raise ToolboxError("INTERNAL_ERROR", "格式化执行失败。") from None
        finally:
            logger.info(
                "request=%s operation=%s status=%s elapsed_ms=%d",
                request_id,
                operation,
                status,
                (time.monotonic() - start) * 1000,
            )

    async def _execute(self, operation, request):
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "backend.src.core.worker",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        payload = json.dumps(
            {
                "operation": operation,
                "request": request.model_dump(),
                "limits": self.limits.model_dump(),
            },
            ensure_ascii=True,
        ).encode()
        try:
            output, _ = await asyncio.wait_for(
                process.communicate(payload), self.limits.timeout_seconds
            )
            return self._decode(process.returncode, output)
        except TimeoutError:
            raise ToolboxError("TIMEOUT", "格式化计算超时；工作进程已终止。") from None
        finally:
            # MCP cancellation is an AnyIO scope; shield reaping from that scope.
            with anyio.CancelScope(shield=True):
                if process.returncode is None:
                    process.kill()
                await process.wait()

    def _decode(self, returncode, output):
        if returncode:
            code = (
                "RESOURCE_LIMIT"
                if returncode in (-signal.SIGKILL, -signal.SIGXCPU)
                else "INTERNAL_ERROR"
            )
            raise ToolboxError(code, "格式化工作进程未完成。")
        try:
            response = json.loads(output)
            if "error" in response:
                raise ToolboxError(response["error"]["code"], response["error"]["message"])
            return FormatResult.model_validate(response["result"])
        except (ValueError, KeyError):
            raise ToolboxError("INTERNAL_ERROR", "工作进程结果无效。") from None
