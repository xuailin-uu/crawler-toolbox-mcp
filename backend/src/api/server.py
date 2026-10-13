import argparse
import logging
import sys

from backend.src.api.http import http_middleware, load_http_limits
from backend.src.api.sdk import FastMCP, ToolError
from backend.src.api.validation import SafeValidationMiddleware
from backend.src.core.config import Limits, load_limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.formatting import FormatResult
from backend.src.schemas.registry import INPUT_MODELS

DESCRIPTIONS = {
    "format_json": "离线 JSON 排版/压缩；拒绝重复键及非 JSON 常量，保留数字字面量和键顺序。",
    "format_python_dict": "静态排版 Python dict 字面量；支持 list/标量，拒绝重复键、展开和代码。",
    "format_headers": "离线逐行 Header 排版；保留重复字段、冒号及空值，拒绝折行、控制字符和 body。",
    "format_cookies": (
        "离线 Cookie 或逐行 Set-Cookie 排版；保留同名项、Expires 逗号和属性，不合并响应头。"
    ),
    "format_url": (
        "保留原始 HTTP/HTTPS URL；有序展示 query，仅按指定 literal/form 语义单次 UTF-8 解码。"
    ),
    "format_text": "规范化换行为 LF/CRLF；仅显式启用时删除行尾空白，保留行顺序和空行。",
    "format_javascript": "仅 JavaScript 排版，不执行/解包或验证语法；保留转义，结果附复核告警。",
    "format_html": "保守 HTML 排版；标签须显式配对，混合文本及空白敏感子树保持原样，不修复 HTML。",
}


def _adapter(operation, schema, runner):
    async def invoke(request):
        try:
            return await runner.run(operation, request)
        except ToolboxError as error:
            raise ToolError(str(error)) from None

    # Types come only from our registry, never from caller text. FastMCP derives stable schemas.
    invoke.__annotations__ = {"request": schema, "return": FormatResult}
    return invoke


def create_server(limits: Limits | None = None) -> FastMCP:
    limits = limits or load_limits()
    server = FastMCP(
        "crawler-toolbox-mcp",
        version="0.1.0",
        # SDK JSON Schema validation runs before middleware and may echo invalid values.
        # Our middleware validates the strict Pydantic contracts first, without input details.
        strict_input_validation=False,
        mask_error_details=True,
        tasks=False,
        middleware=[SafeValidationMiddleware()],
        instructions="仅处理调用者提供的离线文本；不发送请求、不读取引用文件、不执行输入代码。"
        f"当前上限：输入{limits.max_input_bytes}字节，结果{limits.max_output_bytes}字节，"
        f"嵌套{limits.max_depth}层，节点{limits.max_nodes}，条目{limits.max_items}，"
        f"计算{limits.timeout_seconds}秒，并发{limits.max_concurrency}。"
        "所有超限拒绝，结果可能包含敏感输入，请由客户端妥善处理。",
    )
    runner = FormattingRunner(limits)
    for name, schema in INPUT_MODELS.items():
        server.tool(
            name=name,
            description=DESCRIPTIONS[name],
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )(_adapter(name, schema, runner))
    return server


def main():
    parser = argparse.ArgumentParser(description="离线格式化 MCP：本机 HTTP 或 stdio。")
    parser.add_argument("--stdio", action="store_true", help="使用 stdio（不监听 HTTP）。")
    parser.add_argument("--port", type=int, default=8081, help="本机 HTTP 端口，默认 8081。")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(message)s")
    # FastMCP debug logs include tool arguments; keep protocol/tool payloads out of logs.
    logging.getLogger("fastmcp.server.server").setLevel(logging.INFO)
    logging.getLogger("mcp").setLevel(logging.INFO)
    try:
        server = create_server()
        http_limits = load_http_limits() if not args.stdio else None
    except ValueError:
        sys.stderr.write("Invalid TOOLBOX resource configuration\n")
        raise SystemExit(2) from None
    if args.stdio:
        server.run(transport="stdio", show_banner=False)
    else:
        server.run(
            transport="streamable-http",
            host="127.0.0.1",
            port=args.port,
            log_level="debug",
            path="/streamable",
            show_banner=False,
            stateless_http=True,
            middleware=http_middleware(args.port, http_limits),
            uvicorn_config={
                "access_log": False,
                "limit_concurrency": http_limits.max_connections,
                "timeout_keep_alive": 5,
                "timeout_graceful_shutdown": 5,
            },
        )


if __name__ == "__main__":
    main()
