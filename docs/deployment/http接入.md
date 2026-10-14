# 本机 Streamable HTTP 接入

当前用户明确要求的运行参数：`transport="streamable-http"`、`host="127.0.0.1"`、
`port=8081`、`log_level="debug"`、`path="/streamable"`。根 `main.py` 和安装命令默认使用这一配置。
stdio 保留为显式 `--stdio` 模式，已有 stdio 客户端需要同步参数。

## 启动与调用

项目环境已安装。在项目根目录使用两个终端依次运行（只访问本机，无数据库或外部业务调用）：

```bash
# 终端一：本地服务监听，手动 Ctrl+C 结束
.venv/bin/python main.py

# 终端二：批量客户端，自动初始化、发现工具、执行428个用例并汇总
.venv/bin/python scripts/test_call.py
```

地址：`http://127.0.0.1:8081/streamable`。脚本只连接既有接口，不启动服务、不关闭手动启动的服务。
客户端覆盖全部 29 个工具，177 个成功样本和251个预期错误；每项输出 PASS/FAIL，失败后继续。
成功时检查输入/输出 schema、content 与 structuredContent 一致性和关键结果；
失败时校验 MCP isError 与错误分类，不回显 SDK 内部异常输入。
最终失败为0时退出码0，存在失败、连接失败或批量超时时退出码1，筛选无用例时为2。
限额用例以服务默认资源配置为基准；调整过配置时失败不一定代表实现错误。
单次调用最多等待15秒，整个脚本最多300秒；客户端等待超时不等价于取消 stateless HTTP 计算。

```bash
# 只列用例：不连接服务
.venv/bin/python scripts/test_call.py --list

# 仅正则组；仅单个时间工具（均只调用本机 MCP）
.venv/bin/python scripts/test_call.py --group regex
.venv/bin/python scripts/test_call.py --tool time_difference

# 多工具筛选及结果预览；预览最多1500字符，校验仍使用完整结果
.venv/bin/python scripts/test_call.py --tool regex_match --tool regex_replace --show-results

# 独立本机端口，仅允许无凭据的 loopback HTTP 地址
.venv/bin/python scripts/test_call.py --url http://127.0.0.1:8082/streamable
```

格式化、时间、正则用例位于 `scripts/formatting_cases.py`、`time_cases.py`、`regex_cases.py`；
编码、摘要和 HMAC 用例位于 `scripts/codec_cases.py`，可用 `--group codecs` 筛选。
加解密/密钥用例位于 `scripts/crypto_cases.py`，可用 `--group crypto` 筛选。
AES 成功样本先调用 generate_key 获取本实例密钥；生成密钥预览脱敏。
公共参数/基础样本由 `scripts/call_cases.py` 组合，可按 Case 的 request/error/expected/contains 增加样本。
工具契约见 [格式化](../api/格式化工具.md)、[时间与正则](../api/时间与正则工具.md)
与 [编码摘要和 HMAC](../api/编码摘要与HMAC工具.md)。
加解密参数见 [加解密与密钥](../api/加解密与密钥工具.md)。
服务缺少新工具时该工具的用例会失败并提示确认服务版本；客户端不自动重启服务。
这是 MCP HTTP 协议接口：初始化后通过 JSON-RPC `tools/list`、`tools/call` 使用工具。
普通 GET 页面、REST 风格请求或仅发送 `{text: ...}` 均不等价于 MCP 调用。
FastMCP Client 根据 HTTP URL 选择传输并处理 JSON/SSE 响应。

HTTP 采用显式 `stateless_http=True`：每个请求使用临时协议会话，不保留跨请求的 Session ID。
不支持跨请求的服务器推送、订阅、会话恢复或依赖持久会话的取消通知；业务工具不依赖会话。
AES nonce 账本保留在同一服务进程中，协议会话无状态不代表密钥使用账本无状态。
多实例须固定到密钥生成实例，重启后新密钥才可加密；旧密钥解密不依赖账本。
客户端超时只结束客户端等待，计算仍受 Worker wall-clock/CPU/内存上限约束；不能宣称 stateless
HTTP 客户端取消与 stdio MCP 取消通知拥有相同语义。当前工具均为短时离线操作。

## 本机运行边界

- 主机固定监听 IPv4 loopback；仅 `127.0.0.1:当前端口`、`localhost:当前端口` 为允许 Host。
- Origin 缺省允许 SDK/命令行客户端；存在时仅允许这两个 Host 的 `http://` Origin；重复/其他 Origin 拒绝 403。
- Host 缺失/重复/其他主机拒绝 421，不向其他站点开放 CORS。
- 完整 HTTP 请求体默认 1 MiB，在协议解析前检查 Content-Length 和流式 chunk；超限返回 413。
- Uvicorn 默认连接/活跃任务并发 32，超限返回 503；计算进程默认并发 2，满载返回 BUSY。
- keep-alive 空闲 5 秒；正常关闭等待最多 5 秒并取消剩余任务。业务超时/内存/输出配置沿用工具限制。
- Uvicorn 按要求使用 debug；会打印业务输入的 FastMCP server 和 MCP 协议日志保持 INFO。
  HTTP access log 关闭，避免路径/query 被记录；应用日志仍只记录操作、标识、状态及耗时。

本机配置明确使用 HTTP 明文、无认证，不读取任何认证密钥；适用范围为用户指定的同机开发调用。
HTTPS、鉴权、可信代理、公网/LAN 暴露及生产部署未实施。公开部署需要另行确定外部入口、TLS 和身份策略，
不能将当前 loopback 测试当作公网发布或生产验收。

## 兼容依据与验收

已核对 FastMCP 2.14.7 安装版本的 run/http_app 源码与
[对应版本运行文档](https://github.com/PrefectHQ/fastmcp/blob/v2.14.7/docs/deployment/running-server.mdx)、
[客户端传输文档](https://github.com/PrefectHQ/fastmcp/blob/v2.14.7/docs/clients/transports.mdx)。
HTTP 上限复用 MCP Python SDK 1.30.0 的 RequestBodyLimitMiddleware；未增加独立 HTTP API 框架或升级依赖。

独立 HTTP 验收使用 SDK 1.30.0 的 `streamable_http_client` 与 `ClientSession`，启动隔离端口的真实服务，
发现 29 工具、校验输出 schema、调用成功/预期错误、验证 stateless 会话、Origin/Host 和固定/流式请求体边界，
并验证 debug 下的敏感样本未进入服务日志。测试服务退出后核对 PID/端口释放。
批量客户端另通过独立临时端口的真实 HTTP 服务验证；既有8081共享服务未自动重启。
自动化记录见功能计划。
