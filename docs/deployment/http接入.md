# 本机 Streamable HTTP 接入

当前用户明确要求的运行参数：`transport="streamable-http"`、`host="127.0.0.1"`、
`port=8081`、`log_level="debug"`、`path="/streamable"`。根 `main.py` 和安装命令默认使用这一配置。
stdio 保留为显式 `--stdio` 模式，已有 stdio 客户端需要同步参数。

## 启动与调用

项目环境已安装。在项目根目录使用两个终端依次运行（只访问本机，无数据库或外部业务调用）：

```bash
# 终端一：本地服务监听，手动 Ctrl+C 结束
.venv/bin/python main.py

# 终端二：约 20 行客户端，自动初始化、发现工具、调用 JSON 格式化
.venv/bin/python scripts/test_call.py
```

地址：`http://127.0.0.1:8081/streamable`。脚本只连接既有接口，不启动服务、不关闭手动启动的服务。
修改 `request` 和工具名可测试 [其余工具](../api/格式化工具.md)。服务器可以独立运行，客户端按需连接。
这是 MCP HTTP 协议接口：初始化后通过 JSON-RPC `tools/list`、`tools/call` 使用工具。
普通 GET 页面、REST 风格请求或仅发送 `{text: ...}` 均不等价于 MCP 调用。
FastMCP Client 根据 HTTP URL 选择传输并处理 JSON/SSE 响应。

HTTP 采用显式 `stateless_http=True`：每个请求使用临时协议会话，不保留跨请求的 Session ID。
不支持跨请求的服务器推送、订阅、会话恢复或依赖持久会话的取消通知；业务工具不依赖会话。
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
发现 8 工具、校验输出 schema、调用成功/预期错误、验证 stateless 会话、Origin/Host 和固定/流式请求体边界，
并验证 debug 下的敏感样本未进入服务日志。测试服务退出后核对 PID/端口释放。
用户 8081 接口和约 20 行脚本另行手动测试；自动化记录见功能计划。
