# 资源配置

服务创建时读取下列环境变量，配置非法时退出，诊断不回显配置值。默认值适用于当前离线工具：

| 环境变量 | 默认值 | 允许范围 | 作用 |
| --- | --- | --- | --- |
| `TOOLBOX_MAX_INPUT_BYTES` | 131072 | 1–1048576 | 格式化原始文本；其他工具完整 request JSON 的 UTF-8 字节数（含密钥、签名） |
| `TOOLBOX_MAX_OUTPUT_BYTES` | 1048576 | 1–8388608 | 完整结构化结果 JSON 的 UTF-8 字节数 |
| `TOOLBOX_MAX_DEPTH` | 64 | 1–100 | JSON/dict/JS/HTML 嵌套 |
| `TOOLBOX_MAX_NODES` | 10000 | 1–100000 | 数据/AST/HTML 节点、JS token、正则匹配/捕获节点 |
| `TOOLBOX_MAX_ITEMS` | 1000 | 1–10000 | Header、Cookie/属性、query 条目、正则匹配/模板数量 |
| `TOOLBOX_TIMEOUT_SECONDS` | 5 | 大于 0，至 60 | 单次工作进程通信和计算时间 |
| `TOOLBOX_MAX_CONCURRENCY` | 2 | 1–16 | 活跃计算数量；满载立即拒绝 |
| `TOOLBOX_MEMORY_MB` | 256 | 128–1024 | 每个计算进程的虚拟内存上限 |
| `TOOLBOX_REGEX_TIMEOUT_SECONDS` | 0.5 | 大于 0，至 10 | 正则实际引擎运算上限；调用者只能降低 |
| `TOOLBOX_AES_MAX_KEYS` | 1024 | 1–10000 | 单实例累计 AES 密钥登记数，不淘汰计数；满后需重启并生成新密钥 |
| `TOOLBOX_AES_MAX_CALLS` | 1048576 | 1–1048576 | 单密钥加密次数上限，分配后失败仍消耗次数 |
| `TOOLBOX_AES_KEY_TTL_SECONDS` | 86400 | 1–86400 | AES 密钥从登记起可加密的秒数，过期须换新密钥；不限制解密 |

每次调用启动一个受限进程，不缓存用户输入或结果。CPU 秒数取 timeout 向上取整（至少 1 秒），
硬限制再增加 1 秒；wall-clock 超时或取消时父进程 kill 并 wait 回收。
AES 加密仅接受本实例生成的 AES 密钥；Runner 保存随机实例 HMAC 指纹、时间与计数，
不保留原始密钥。96 位计数 nonce 在派发前分配，超时、取消或输出超限后不回退。
实例关闭时账本消失，新实例拒绝旧密钥继续加密。完整策略见 [加解密契约](../../docs/api/加解密与密钥工具.md)。
该时间从工作进程创建后计算，包含模块加载/IPC，不代表端到端 MCP 响应耗时。
内存限制是进程地址空间限制，不是容器或整个 MCP 服务的内存限额。

输入和输出上限应用于工具业务数据；stdio 模式底层 SDK 会先读取和解析协议帧。
HTTP 模式额外在 SDK 解析前限制完整请求体，默认 1 MiB，支持有/无 Content-Length 的请求。
结构化结果包含文本/条目/捕获/时间信息，SDK 还会封装 content/structuredContent，整个协议响应可大于上述业务上限。

示例（只启动本地服务，不调用外部系统）：

```bash
TOOLBOX_TIMEOUT_SECONDS=3 TOOLBOX_MAX_CONCURRENCY=1 .venv/bin/python main.py
```

客户端也可通过其 MCP 配置的 `env` 字段传入这些变量。环境中无需密钥或凭据。

HTTP 额外变量（仅 HTTP 启动时读取）：`TOOLBOX_HTTP_MAX_BODY_BYTES` 默认 1048576，允许 1024–8388608；
`TOOLBOX_HTTP_MAX_CONNECTIONS` 默认 32，允许 4–128。超过 HTTP 请求体返回 413；
Uvicorn 连接/活跃任务并发满载返回 503，工具计算并发仍按前述配置返回 BUSY。
默认端口 8081，测试/本地联调可用 `--port` 修改；监听主机固定为 127.0.0.1。
