# Crawler Toolbox MCP

Python 爬虫开发工具箱，通过 **MCP 协议**提供 29 个离线工具，支持本机 HTTP 和 stdio 接入。
只处理传入数据，不发送业务请求、不执行输入代码、不读取输入引用的文件。

| 分类 | 能力 |
| --- | --- |
| 格式化，8 个 | JSON、Python dict、Header、Cookie、URL、文本、JavaScript、HTML |
| 时间，5 个 | 当前时间、时间戳/日期互转、时区转换、时间差 |
| 正则，3 个 | 常见模板、匹配提取、字面量替换 |
| 请求转换，3 个 | cURL 解析、Requests 静态解析、双向转换 |
| 编码/摘要/HMAC，5 个 | 编码、解码、摘要计算、HMAC 计算与校验 |
| 加解密/密钥，5 个 | 随机密钥生成、Fernet 和 AES-GCM 加解密 |

## 1. 安装与启动

使用 Linux/WSL、Git 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。推荐 Python 3.12，元数据要求 ≥ 3.12；尚未验证原生 Windows。无需数据库、前端或 Docker。

```bash
mkdir -p ~/apps
git clone --branch develop https://github.com/xuailin-uu/crawler-toolbox-mcp.git ~/apps/crawler-toolbox-mcp
cd ~/apps/crawler-toolbox-mcp
uv python install 3.12
uv sync --locked --python 3.12 --no-dev
.venv/bin/python main.py
```

在项目根目录执行命令，无需激活虚拟环境。HTTP 地址为 **`http://127.0.0.1:8081/streamable`**；按 `Ctrl+C` 停止服务。

```bash
# 更换端口，客户端地址也要同步修改
.venv/bin/python main.py --port 8082
# stdio：通常交给 MCP 客户端启动，不监听 HTTP 端口
.venv/bin/python main.py --stdio
```

HTTP 固定监听本机，无 HTTPS 或鉴权，Host/Origin 也限于本机地址，不能直接改用服务器 IP 对外访问。
常驻运行时，进程管理器的工作目录设为项目根目录，启动命令使用绝对路径，日志收集 stderr。

## 2. 配置 MCP 客户端

常见 HTTP 配置如下，需先启动服务；客户端选择 **Streamable HTTP**，具体设置入口以客户端为准。

```json
{"mcpServers":{"crawler-toolbox":{"url":"http://127.0.0.1:8081/streamable"}}}
```

stdio 配置由客户端管理服务生命周期；将下面两个绝对路径替换为自己的安装位置。

```json
{
  "mcpServers": {
    "crawler-toolbox": {
      "command": "/home/your-user/apps/crawler-toolbox-mcp/.venv/bin/python",
      "args": ["/home/your-user/apps/crawler-toolbox-mcp/main.py", "--stdio"]
    }
  }
}
```

Windows 客户端需支持 WSL 启动方式。stdio 的输入输出仅用于 MCP 协议。

## 3. 用 Python 调用接口

这是 MCP 接口，**没有 `/convert_request` 等 REST 路由**。客户端库会处理初始化、工具发现及 JSON/SSE 响应。
将下例保存为根目录的 `client_example.py`，保持 HTTP 服务运行，在另一终端执行 `.venv/bin/python client_example.py`。

```python
import asyncio
from fastmcp import Client

async def main():
    async with Client("http://127.0.0.1:8081/streamable") as client:
        tools = await client.list_tools()
        print("工具数量：", len(tools))
        result = await client.call_tool_mcp("convert_request", {"request": {
            "source": "curl", "target": "requests",
            "text": "curl -L -X POST 'https://example.test/api' "
                    "-H 'Content-Type: application/json' --data-raw '{\"id\":1}'",
        }})
        if result.isError:
            print("调用失败：", result.content[0].text)
            return
        data = result.structuredContent
        print(data["text"])
        print("过滤选项：", data["filtered_options"])
        print("告警：", data["warnings"])

asyncio.run(main())
```

所有业务参数都必须放在 `{"request": {...}}` 中。反向转换将 source/target 改为 `requests`/`curl`，text 传入 Requests 代码。示例域名仅作文本，不会被访问。

| 返回字段 | 含义 |
| --- | --- |
| `isError` | true 表示工具失败，错误说明在 content 文本块中 |
| `structuredContent` | 成功的业务结果；转换/格式化取 text，其他工具按 schema 取 data、digest、verified 等 |
| `warnings` / `filtered_options` | 转换结果中的告警与被过滤选项；使用生成代码前检查 |

自行实现 HTTP 客户端时，按 `initialize` → `notifications/initialized` → `tools/list` / `tools/call` 调用 JSON-RPC，并处理 JSON/SSE 响应。建议直接使用上述 SDK。

## 4. 配置、限制与排错

资源变量在启动时读取，不自动加载 `.env`。例如：

```bash
TOOLBOX_TIMEOUT_SECONDS=10 TOOLBOX_MAX_CONCURRENCY=4 .venv/bin/python main.py
```

默认输入 128 KiB、业务结果 1 MiB、Worker 超时 5 秒、计算并发 2；HTTP 请求体另限 1 MiB。完整环境变量与范围见 [资源配置](backend/config/README.md)。

| 问题 | 处理 |
| --- | --- |
| 连接失败或工具仍旧 | 确认服务运行、端口/路径一致；更新代码或配置后重启自己的 HTTP 服务，或重连 stdio |
| HTTP 403 / 421 / 413 | 分别检查 Origin、Host、协议请求体大小 |
| INVALID_INPUT / UNSUPPORTED_INPUT | 按工具 schema 检查参数包装、类型与允许语法 |
| BUSY / TIMEOUT / OUTPUT_LIMIT | 并发已满、计算超时、完整结果超限；不等于正常无匹配 |
| AUTHENTICATION_FAILED | 认证解密失败，不返回明文，也不猜测具体失败因素 |
| 运行生成代码缺少 requests | 执行 `uv sync --locked` 安装 dev 依赖组，再用项目解释器运行 |

cURL 默认 compatible 模式过滤附属选项并告警，strict 可保留严格拒绝边界；常见抓包方言可适配，未知选项、多请求或无法还原的正文仍拒绝。参数值原样生成，不改为环境变量、不自动修复 JSON。自行执行生成代码会访问其目标接口，是独立操作。

编码须显式指定；Base64 不是加密，摘要不能解密。AES-GCM 加密只接受同一实例 generate_key 生成的密钥，默认有效 24 小时、最多加密 1048576 次；重启后须换新密钥，旧密钥仍可解密。AAD 必须一致，原始密钥不要在别处复用来加密。

服务不记录业务输入/输出，但返回内容可能包含 Cookie、Authorization、正文或密钥，调用方应妥善处理。
部署仅依赖根目录入口、backend/、pyproject.toml 和 uv.lock；docs/、scripts/、tests/ 为本地资料，不作为新克隆仓库的运行前提。
客户端示例基于 [FastMCP 2.14.7](https://github.com/PrefectHQ/fastmcp/blob/v2.14.7/docs/clients/tools.mdx)，实际依赖以 uv.lock 为准。
