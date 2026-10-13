# 001 格式化工具：实施与验收

日期：2026-10-13。授权范围：依据参考资料搭建所需基础目录，实现格式化工具并启动测试调用。
已有 develop 分支与未跟踪的初始化文件由用户提供，实现与联调阶段在其基础上增量开发。
用户后续明确授权“代码变更提交”，按代码/测试与文档分批本地提交，不推送。

## 依据与范围

参考资料从正则末段开始，前半部分缺失；保留原文件，并按现有章节 13–15 和 AGENTS.md 的边界实施。
基础范围：JSON、dict、Header、Cookie、URL、文本、JS、HTML；不扩大为请求转换、正则、密码或时间。
用户后续明确授权本机 Streamable HTTP：`127.0.0.1:8081/streamable`，按指定参数实现默认启动与 HTTP 客户端调用。
目录按职责建立 api/core/services/schemas/utils、backend/config、tests/backend、tests/e2e、scripts 与相关文档。
不为目录示意创建空的功能目录；logs 为忽略的运行路径，当前日志仅输出 stderr。
RequestSpec 属于后续请求转换契约，本次没有相关消费者，因此不提前创建占位模型。

## 完成项

- [x] 输入、结果、错误分类及资源配置，工具模式与 strict 参数校验。
- [x] 8 个离线服务，重复项、数字精度、单次解码及保守 HTML/JS 排版。
- [x] MCP 注册、发现/schema、ToolError 和安全校验层，支持 stdio 和本机 Streamable HTTP。
- [x] 有界工作进程、并发拒绝、超时/取消 kill 与 wait 回收。
- [x] 单元/进程测试与独立 MCP 客户端启动调用。
- [x] README、工具契约、架构/依赖依据、开发及接入说明。
- [ ] 用户所用客户端接入与 HTML/JS 结果人工验收（独立门禁）。

## 验证记录

本地 Python 3.12.3 / Linux，使用 `.venv` 与 uv。版本：FastMCP 2.14.7、MCP SDK 1.30.0、
jsbeautifier 1.15.4、Pydantic 2.14.1、AnyIO 4.15.1、pytest 8.4.2、Ruff 0.14.14。
详细官方依据与内部钩子兼容限制见架构文档。

后端测试先运行，完整测试随后运行。首次后端运行暴露未知操作的错误分类问题，已修复；首次客户端运行
发现 SDK 提前校验的错误输出与 JS 默认静态解包，分别通过安全校验层和关闭 unpack 钩子修复并补测。
最终结果如下；静态通过不替代 MCP 接入与用户验收。

| 实际执行命令/检查 | 最终结果 |
| --- | --- |
| `uv sync --locked` | 成功，锁文件与隔离环境一致 |
| `.venv/bin/python -m pytest tests/backend -q` | 92 通过，0 失败（含启动警告及 HTTP 边界回归） |
| `.venv/bin/python -m pytest tests -q` | 98 通过，0 失败；含 4 项 stdio 和 2 项真实 HTTP 接入测试 |
| `.venv/bin/python scripts/mcp_smoke.py` | 发现 8 工具，8 个成功调用，9 个预期错误；schema/content 与安全日志检查通过 |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 34 个文件通过 |
| `uv build` | sdist 与 wheel 均成功，包内包含服务/Worker 和命令入口 |
| 安装入口从 `/tmp` 启动（独立 SDK，显式 `--stdio`） | 8 工具发现、1 个成功调用；证明启动不依赖项目 cwd |
| `git diff --check`、新增文件直接内容检查 | 通过；参考资料正文不变、提交前统一换行；Markdown 围栏与本地链接通过 |
| `.venv/bin/python main.py` + `.venv/bin/python scripts/test_call.py` | 实际 8081 HTTP 发现 8 工具并成功调用 JSON；脚本不启动/关闭服务 |
| 测试后资源检查 | 本次测试启动的服务/Worker 已关闭，8081 与自动化临时端口释放；用户已有服务保留 |

图谱核对采用 Verify 层级，最终 generation 为 `2026-10-13T05:16:17Z`；已检查任务文件覆盖。
docs、scripts、tests/e2e 被图谱主动排除，采用直接源码/文档检查和实际测试验证；
覆盖结果仅代表无已记录解析问题，不宣称图谱完整性。

2026-10-13 启动提示修正：确认 FastMCP 2.14.7 导入认证适配模块触发 Authlib 1.8.0 的两条已知
弃用警告。统一 SDK 导入入口仅在导入期间按警告类型、消息及触发模块定向过滤，随后恢复设置；
这不是上游接口迁移，不升级/降级依赖或改写 site-packages。新增回归测试确认新进程导入没有这两条提示、
其他消息/模块/运行时警告保持可见、过滤作用域结束后相同提示仍可正常发出；MCP smoke 同时检查 stderr。
此轮图谱报告 SDK/测试为新文件、入口源文件已变更、scripts/docs 排除，已直接读取相应源码作为验证依据。

## 已知边界

- 输入/完整业务结果有限额，HTTP 入口另有请求体/连接上限；stdio SDK 协议帧与整个父服务未设容器级内存限制。
- 格式化不是任意语法或协议验证；HTML 显式配对、保守支持，JS 结果须复核。
- 原生 Windows、用户桌面客户端、HTML/CSS 视觉及公网 HTTPS/鉴权/生产部署未验证。
- 未配置静态类型检查；未新增数据库、缓存、请求发送或密码接口。
- FastMCP/Authlib 两条已知启动弃用提示在 SDK 导入作用域内定向过滤；上游认证接口尚未迁移，依赖版本不变。
- 用户验收前不自动推进下一阶段；只执行已授权的本地提交，不推送、发布或外部写入。

复现命令按 [本地开发](../development/本地开发.md) 顺序执行。当前环境安装及自动化已由本次完成；
用户本机 HTTP 验收按 [HTTP 接入](../deployment/http接入.md) 顺序启动服务、执行客户端脚本。
测试服务不会作为常驻服务保留；本次按后续授权本地提交，不推送或部署到外部主机。

本地提交范围：实现、依赖与测试为一个职责提交，契约/架构/接入/验收记录及参考资料为另一个职责提交。
参考资料仅将 CRLF 统一为 LF 并补齐末尾换行，正文内容校验保持不变；忽略虚拟环境、缓存与 dist 产物。

HTTP 接入回归补充：首次全部调用通过，但测试终止使用 SIGTERM 时 Uvicorn 恢复并重发信号，
退出码为 -15；测试清理改为模拟正常 Ctrl+C 的 SIGINT 并等待退出，随后真实 HTTP 与完整回归通过。
HTTP 采用显式 stateless 模式，不保留会话 ID；不同于 stdio 的取消/会话语义见 HTTP 接入文档。
SDK 1.30.0 使用新的 `streamable_http_client` 名称，避免调用已弃用的别名。
