# 003 请求转换：实施与验收

2026-10-13，用户授权实现请求转换工具。开始时 develop 跟踪 origin/develop，ahead 3，工作区干净。
本阶段只做离线表示转换，不发送请求、不读取输入引用文件、不执行输入代码。
不提交、不推送、不发布，不自动进入密码阶段；用户客户端验收仍为独立门禁。

实现 parse_curl、parse_requests、convert_request，共 19 个 MCP 工具。
先定义 RequestSpec v1、结构结果和限制，再接入静态解析、渲染与 Worker 分发。
保留原文、原始 URL/query、重复头、空头/默认头抑制、UTF-8 body 与文件引用。
不能等价表达的重复头/抑制头/文件引用转 Requests 明确拒绝；参数白名单见工具契约。
同源转换允许规范化；不承诺任意 cURL、Requests 程序或线上字节等价。

职责划分：schemas/requests 定义数据；curl_request/python_request 静态解析；request_common
校验共享字段；request_conversion 渲染；注册和调度复用现有层。
部分解析函数超过 50 行：其顺序校验需要保留解析状态，已按源格式及调用参数/结果构建职责拆分；
源文件均小于 400 行，不借助执行型解析器。后续增加参数时继续评估拆分。

未新增依赖或修改锁文件，使用 Python 标准库 shlex/ast/json/urllib.parse。
官方资料及其版本区别见 [工具契约](../api/请求转换工具.md)。

## 依赖与实际检查

实际环境 Python 3.12.3、FastMCP 2.14.7、MCP SDK 1.30.0、Pydantic 2.14.1、
pytest 8.4.2、Ruff 0.14.14。本次没有修改 pyproject.toml/uv.lock，也未安装 Requests/cURL。
官方文档动态版本仅作语义依据，不代表执行这些客户端验证了网络行为。

新增单元测试覆盖重复 query/header、空值、中文、JSON/表单、字面量变量、双向转换、
文件引用、静态代码边界、shell 操作符、引号/换行、头抑制、非法 Unicode、AST/展开深度、
节点/字段/输入/输出限额。复用已有 Worker 的超时、取消与并发回收测试。
独立客户端发现与 schema、成功/失败、错误脱敏和 stdio 输出纪律均沿用并扩展。

首次相关单元测试 42 通过、1 失败：静态 tuple 被内部列表表示后未转回 urlencode 要求的 tuple，已修复。
首次全量 232 通过、3 失败：新增客户端 cURL 样例的含 & URL 未引用，已修正样例；保留拒绝不合法 shell 语法。
最终源码增加非法 Unicode、展开/AST 深度和引号内反斜杠换行边界，检查记录如下。

| 实际命令/检查 | 结果 |
| --- | --- |
| `.venv/bin/python -m pytest tests/backend/test_request_conversion.py -q` | 53 通过、0 失败 |
| `.venv/bin/python -m pytest tests/backend -q` | 237 通过、0 失败 |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 52 个文件通过 |
| `uv build` | sdist/wheel 成功；仅本地构建，未发布 |
| `git diff --check`、新增源码空白、7 份本次 Markdown 本地链接/围栏 | 通过 |

批量 HTTP 调用同步为 338 项：格式化118、时间114、正则88、请求转换18；
153 个成功样本、185 个预期错误。`--group requests` 可筛选新增工具调用与参数边界。
这些调用只连接测试 fixture 启动的本机服务；未访问 example.test 等样例目标。

图谱以 Verify 层级核对原有注册与 Worker 调度，generation 为 2026-10-13T07:36:52Z。
最终 coverage 表示本次新增文件 not_tracked、修改代码 metadata_changed，docs/scripts/e2e 主动排除。
已直接读源码与差异，并用实际客户端测试验证；未宣称旧图谱已包含本次代码或完整无遗漏。

## 用户客户端验收

自动化验证无需用户额外执行命令。用户客户端和实际外部请求发送均未验收；不推进后续阶段。
如果正在运行旧的本机服务，需要自行加载新代码：

1. 在该服务原终端 Ctrl+C 结束旧进程，再运行 `.venv/bin/python main.py`。
   这是本机进程操作，不写数据库、不调用外部服务。stdio 客户端重连可启动新进程。
2. 使用 [工具契约](../api/请求转换工具.md) 中三个公开样本发现并调用新工具。
   本机客户端操作，不发送样例请求；检查结构、告警和重复头转 Requests 的拒绝。
3. 验收后关闭本次自己启动的服务。

本次未提交、推送、重启或关闭既有共享服务，无数据库操作，无下一阶段自动实施。

最终完整回归：`.venv/bin/python -m pytest tests -q` **245 通过、0 失败**，
含 4 项 stdio 和 4 项真实本机 HTTP 测试；HTTP CLI 338 项全部通过。
独立 stdio SDK 发现19工具、19标准成功、22预期错误，并验证 schema/错误标记/日志脱敏。
`--group requests --list` 实际列出18项且不连接服务。

资源检查：本次各测试 fixture/stdio 客户端已结束并回收服务与 Worker，HTTP fixture 校验临时端口释放。
结束时未发现项目 Worker；保留非本次启动的服务 PID 1242545/1242548，
Python 1242548 监听 127.0.0.1:8081，未操作该共享服务。
