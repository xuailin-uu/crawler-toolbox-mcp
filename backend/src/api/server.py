import argparse
import logging
import sys

from backend.src.api.http import http_middleware, load_http_limits
from backend.src.api.sdk import FastMCP, ToolError
from backend.src.api.validation import SafeValidationMiddleware
from backend.src.core.config import Limits, load_limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.registry import INPUT_MODELS, OUTPUT_MODELS

DESCRIPTIONS = {
    "generate_key": "随机生成 Fernet/AES-GCM 密钥；返回会暴露给客户端；AES 加密登记仅本实例有效。",
    "fernet_encrypt": "标准 Fernet 认证加密；显式原文字节，token 生成时间可见，不回显密钥。",
    "fernet_decrypt": "认证解密标准 Fernet token；可选 TTL 秒数，认证失败不输出明文。",
    "aes_gcm_encrypt": (
        "AES-GCM 认证加密；须使用本实例生成密钥，统一分配12字节 nonce，"
        "有次数/时效限制；显式 AAD，返回版本1封装，密文尾附16字节标签。"
    ),
    "aes_gcm_decrypt": "AES-GCM 认证解密；显式 nonce/密文尾附标签/AAD，错误认证不输出明文。",
    "codec_encode": "离线字节编码为 Base64/Base64URL/Hex/URL；显式输入编码、padding 和 URL 语义。",
    "codec_decode": (
        "严格单次解码 Base64/Base64URL/Hex/URL；显式输出字符编码或字节表示，无有损回退。"
    ),
    "hash_digest": "离线摘要；标准 SHA-2/SHA-3、SM3，旧摘要须启用兼容选项；不可解密。",
    "hmac_compute": "离线 HMAC 计算；显式字节与非空密钥，不回显密钥，输出 Hex/Base64/Base64URL。",
    "hmac_verify": "严格解析认证值并恒定时间校验 HMAC；不匹配返回 verified=false，非法输入为错误。",
    "parse_curl": (
        "离线解析 cURL；默认兼容常见 POSIX/CMD/PowerShell 抓包写法并过滤附属选项，"
        "返回过滤清单/告警；可选 strict。保留核心字段，不执行或读文件。"
    ),
    "parse_requests": "静态解析限定 Requests 调用及字面量变量；拒绝动态表达式和未支持参数。",
    "convert_request": (
        "离线 cURL/Requests 转换；cURL 默认过滤附属选项并适配抓包方言，可选 strict；"
        "返回过滤清单/告警，不保证传输行为等价；重复头或文件引用转 Requests 明确拒绝。"
    ),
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
    "time_now": "当前时间；显式单位，默认 UTC；默认 floor，返回完整纳秒时间点及余数。",
    "timestamp_to_datetime": "整数时间戳转日期；显式秒/毫秒/微秒/纳秒，默认 UTC，保留纳秒余数。",
    "datetime_to_timestamp": (
        "严格日期转时间戳；无偏移须指定 IANA 时区，重复时间须选 fold，精度不足默认拒绝。"
    ),
    "convert_timezone": (
        "同一时间点转 IANA 时区；无偏移须指定源时区，拒绝不存在时间及未选择的重复时间。"
    ),
    "time_difference": (
        "计算 end-start 的实际时间差；显式单位，默认拒绝精度损失，不计算日历月份差。"
    ),
    "regex_templates": "返回10种常见正则表达式、样本与语法范围；不保证业务有效性。",
    "regex_match": (
        "输入表达式或模板和文本；VERSION0 正向 search/fullmatch/finditer，"
        "返回位置、组和捕获历史；有引擎超时及限额。"
    ),
    "regex_replace": (
        "正则字面量替换；不展开组引用、不执行回调；VERSION0 正向匹配，超时或超限拒绝全部结果。"
    ),
}


def _adapter(operation, schema, runner):
    async def invoke(request):
        try:
            return await runner.run(operation, request)
        except ToolboxError as error:
            raise ToolError(str(error)) from None

    # Types come only from our registry, never from caller text. FastMCP derives stable schemas.
    invoke.__annotations__ = {"request": schema, "return": OUTPUT_MODELS[operation]}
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
        instructions="提供离线文本与时间工具；不发送请求、不读取引用文件、不执行输入代码。"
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
                "readOnlyHint": name not in ("generate_key", "aes_gcm_encrypt"),
                "destructiveHint": False,
                "idempotentHint": name
                not in (
                    "time_now",
                    "generate_key",
                    "fernet_encrypt",
                    "fernet_decrypt",
                    "aes_gcm_encrypt",
                ),
                "openWorldHint": False,
            },
        )(_adapter(name, schema, runner))
    return server


def main():
    parser = argparse.ArgumentParser(description="离线爬虫工具 MCP：本机 HTTP 或 stdio。")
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
