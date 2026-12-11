"""Private, bounded worker protocol; stdout belongs to the parent pipe, not MCP."""

import json
import math
import resource
import sys

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.registry import INPUT_MODELS


def main():
    payload = json.loads(sys.stdin.buffer.read(8 * 1048576))
    limits = Limits.model_validate(payload["limits"])
    resource.setrlimit(resource.RLIMIT_AS, (limits.memory_mb * 1048576,) * 2)
    cpu = max(1, math.ceil(limits.timeout_seconds))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    try:
        # Import after installing OS limits; input never determines the imported module.
        from backend.src.services.processing import process_offline

        operation = payload["operation"]
        schema = INPUT_MODELS.get(operation)
        if schema is None:
            raise ToolboxError("UNSUPPORTED_INPUT", "未知工具操作。")
        request = schema.model_validate(payload["request"])
        nonce = bytes.fromhex(payload["nonce"]) if payload.get("nonce") is not None else None
        result = process_offline(operation, request, limits, nonce=nonce)
        response = {"result": result.model_dump(mode="json")}
    except ToolboxError as error:
        response = {"error": {"code": error.code, "message": error.message}}
    except MemoryError:
        response = {"error": {"code": "RESOURCE_LIMIT", "message": "工作进程内存上限。"}}
    except Exception:
        response = {"error": {"code": "INTERNAL_ERROR", "message": "内部工具执行失败。"}}
    sys.stdout.write(json.dumps(response, ensure_ascii=True))


if __name__ == "__main__":
    main()
