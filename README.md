# Crawler Toolbox MCP

Python 离线爬虫开发工具箱，使用 FastMCP 提供 Streamable HTTP 和 stdio MCP 接入。当前提供 8 个格式化工具：
JSON、Python dict、Header、Cookie/Set-Cookie、URL query 展示、文本、JavaScript、HTML。

文本操作只处理调用者提供的数据，不发送请求、不抓取网站、不执行输入代码、不读取文本引用的本地文件。
时间工具按显式参数处理日期与单位，当前时间读取本机时钟，时区规则使用部署环境的 IANA 数据。
输出保留在调用结果中，不缓存输入或结果；应用日志只记录操作名、请求标识、状态和耗时。
AES nonce 使用进程内有界指纹/计数账本，不保存原始密钥。
另提供 5 个时间工具（当前时间、时间戳/日期互转、时区转换、时间差）与 3 个正则工具
（10 种常见表达式模板、匹配提取、字面量替换），以及 3 个请求转换工具
（cURL 解析、Requests 静态解析、双向转换），以及 5 个编码/摘要/HMAC 工具、
5 个加解密/密钥工具（Fernet、AES-GCM、随机密钥生成），合计 29 个工具。

## 启动与测试

当前运行基线为 Linux/WSL、Python 3.12，包管理采用 uv 和 `uv.lock`。
在项目根目录依次执行：

```bash
# 写入本地虚拟环境；首次安装会从依赖源下载锁定的软件包
uv sync --locked

# 启动独立 MCP 客户端：自动启动服务、发现工具、成功/失败调用并关闭服务
.venv/bin/python scripts/mcp_smoke.py

# 本地离线测试
.venv/bin/python -m pytest tests/backend -q
.venv/bin/python -m pytest tests -q

# 格式与静态检查
.venv/bin/ruff check backend tests scripts main.py
.venv/bin/ruff format --check backend tests scripts main.py

# 构建本地发布产物，不发布到外部平台
uv build
```

默认入口按当前需求启动本机 HTTP MCP，地址为 `http://127.0.0.1:8081/streamable`。
使用两个终端，按顺序执行：

```bash
# 终端一：启动本地服务，保持运行（只监听 127.0.0.1）
.venv/bin/python main.py

# 终端二：连接已启动的 HTTP 接口，执行438个成功/失败/边界用例；不启动或关闭服务
.venv/bin/python scripts/test_call.py
```

`scripts/test_call.py` 输出逐项 PASS/FAIL 与汇总，校验 schema、预期错误和关键结果；失败后继续，
存在失败时退出码为 1。默认测试全部 29 个工具；`--group regex` 可只测试正则，
`--tool time_difference` 可只测试一个工具，`--show-results` 显示公开样本结果预览，
`--list` 仅列出用例，`--url` 可指定其他本机测试端口。
`--group requests` 可筛选请求转换，`--group codecs` 可筛选编码/摘要/HMAC。
`--group crypto` 可筛选加解密/密钥；AES 成功样本先生成本实例密钥，密钥预览脱敏。
领域用例分存于 `scripts/*_cases.py`，限额样本以服务默认配置为基准。
HTTP 地址是 MCP 协议入口，客户端完成初始化、tools/list 和 tools/call；不是普通 REST `/format_json` 路由。
当前为本机 HTTP 开发配置，不启用 TLS 或鉴权；Host/Origin 受限、请求体与连接并发有限额。
详细边界见 [HTTP 接入](docs/deployment/http接入.md)。

stdio 使用 `.venv/bin/python main.py --stdio`，或 `.venv/bin/crawler-toolbox-mcp --stdio`。
stdio 标准输出仅用于 MCP 协议，日志与依赖诊断写标准错误；原有桌面客户端需添加 `--stdio`。

## MCP 客户端配置示例

HTTP 客户端配置示例：

```json
{"mcpServers":{"crawler-toolbox":{"url":"http://127.0.0.1:8081/streamable"}}}
```

stdio 使用本项目绝对路径；其他目录安装时同步调整两条路径：

```json
{
  "mcpServers": {
    "crawler-toolbox": {
      "command": "/home/projects/crawler-toolbox-mcp/.venv/bin/python",
      "args": ["/home/projects/crawler-toolbox-mcp/main.py", "--stdio"]
    }
  }
}
```

工具参数统一使用 `{"request": {...}}`；JSON 工具调用示例：

```json
{"name":"format_json","arguments":{"request":{"text":"{\"中文\":1}","indent":2}}}
```

## 实现范围与文档

- [文档索引](docs/README.md)：依据、当前计划与验收记录。
- [工具契约](docs/api/格式化工具.md)：参数、结果、错误与格式支持边界。
- [时间与正则契约](docs/api/时间与正则工具.md)：时间单位/时区/纳秒余数、模板和自定义表达式样本。
- [请求转换契约](docs/api/请求转换工具.md)：支持参数、结构、错误与有损边界。
- [编码摘要与 HMAC 契约](docs/api/编码摘要与HMAC工具.md)：显式字节编码、算法白名单、恒定时间校验。
- [加解密与密钥契约](docs/api/加解密与密钥工具.md)：Fernet TTL、AES-GCM/AAD、nonce 与密钥使用边界。
- [架构](docs/architecture/离线格式化架构.md)：职责、依赖依据和资源隔离。
- [后端启动](backend/README.md)、[资源配置](backend/config/README.md)。

JSON 重复键、dict 相同或等价键明确拒绝；Header/Cookie/query 重复项按有序列表返回。
URL 保持原始文本，不重建签名 URL；query 必须指定加号语义。
JavaScript 仅排版、不验证语法；HTML 保守排版，不自动修复标签，空白变化附告警。
时间工具显式选择单位，无偏移日期须指定时区；正则模板仅检查语法形状，自定义表达式有引擎超时与限额。
请求转换默认兼容常见 cURL 抓包方言，过滤附属选项并返回清单/告警；可选 strict。
未知或不能可靠还原的核心字段仍拒绝；字节编码、摘要、HMAC、Fernet、AES-GCM 已接入。
AES 加密必须使用同一运行实例 generate_key 生成的密钥，服务重启后须生成新密钥；历史/外部密钥可解密。
返回密钥会暴露给客户端及可能的模型上下文，须由调用者自行妥善保存。

当前参考资料文件缺少前半部分，从正则段落末尾开始；本次依据现存的实施顺序、验收清单和
`AGENTS.md` 落地上述格式化范围，未改写原始资料。实际依赖及检查记录见功能计划。
