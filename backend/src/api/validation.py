from pydantic import ValidationError

from backend.src.api.sdk import Middleware, ToolError
from backend.src.schemas.registry import INPUT_MODELS


class SafeValidationMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        schema = INPUT_MODELS.get(context.message.name)
        if schema is None:
            raise ToolError("UNSUPPORTED_INPUT: 未知工具。")
        arguments = context.message.arguments
        if not isinstance(arguments, dict) or set(arguments) != {"request"}:
            raise ToolError("INVALID_INPUT: 参数必须是唯一的 request 对象。")
        try:
            schema.model_validate(arguments["request"])
        except ValidationError:
            # SDK validation details may contain input values. Reject first with a safe message.
            raise ToolError("INVALID_INPUT: request 字段、类型或选项无效。") from None
        return await call_next(context)
