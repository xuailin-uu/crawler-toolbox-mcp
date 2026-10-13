# 002 时间与正则工具：实施与验收

日期：2026-10-13。用户授权开发时间处理与正则工具，并要求 10 种常见表达式和自定义表达式匹配。
本阶段不包含请求转换、密码、网络发送或前端。不自动提交、推送、发布或推进其他阶段。
工作开始时 develop 跟踪 origin/develop，工作区干净；在现有 8 工具基础上新增 8 工具。
001 计划中的用户客户端与 HTML/JS 人工验收仍是独立未完成项，此次授权不作为该项通过的证据。

## 契约与范围

- 时间：time_now、timestamp_to_datetime、datetime_to_timestamp、convert_timezone、time_difference。
- 正则：regex_templates（10 种）、regex_match（模板或自定义表达式）、regex_replace（字面量）。
- 复用配置、错误机制、MCP 注册、并发拒绝、Worker 隔离和取消/超时回收。
- 原格式化输入输出契约保留；新工具独立输入输出模型，完整 request/结果 JSON 限额。
- 时间单位显式，UTC 默认；无偏移须源时区，重复本地时间选择 fold，不存在时间拒绝。
- 纳秒使用整数，余数独立保留；大整数结果用十进制字符串，默认拒绝精度损失（当前时间默认 floor）。
- regex 固定 VERSION0 正向语义，引擎超时默认 0.5 秒；未匹配与错误区分，超限不返回部分结果。

详细 schema、模板范围和样本见 [工具契约](../api/时间与正则工具.md)。

## 依赖依据与限制

Python 3.12.3，FastMCP 2.14.7，MCP SDK 1.30.0，Pydantic 2.14.1，pytest 8.4.2，Ruff 0.14.14。
新增直接依赖 regex 2026.9.29，使用 uv 更新 pyproject/uv.lock，未升级其他包。
官方依据：[regex 对应发布文档](https://pypi.org/project/regex/2026.9.29/)、
[datetime 3.12](https://docs.python.org/3.12/library/datetime.html)、
[zoneinfo 3.12](https://docs.python.org/3.12/library/zoneinfo.html)。
Python 文档当前补丁版本可能不同于运行版本；库版本来自实际 metadata 与锁文件。
regex 针对 CPython；项目仍以 Linux/WSL Python 3.12 为本次验证基线，不承诺 PyPy 兼容。

本环境使用 `/usr/share/zoneinfo`，tzdata.zi 标识系统 IANA tzdb **2026c**（rearguard），
未新增 tzdata 包。部署环境需提供 IANA 数据；缺失或未知时区返回安全 INVALID_INPUT。
结果记录 system IANA tzdb 或 tzdata 包版本；系统具体数据库版本由部署记录保存。
支持年 1–9999 的可表示 UTC/本地时间，不支持闰秒；历史秒级时区偏移能够往返。
time_now 读取部署机器时钟，不保证其与外部时间源同步。

regex.VERSION0 与 re 不是同一个引擎。测试核对常见匹配子集，明确记录变长后行断言、重复命名组等扩展差异。
regex 2026.9.29 对冲突 V0/V1 会抛内部 KeyError，服务映射为安全 INVALID_INPUT，未改写依赖源码。
引擎 timeout 不覆盖编译和响应构造；整体由 Worker 的 wall-clock/CPU/内存和输出限额覆盖。
没有用户数据的持久化缓存；工作进程每次调用后退出，库内部表达式缓存不跨调用保留。

## 验证记录

自动化使用离线样本，仅连接自己启动的本机 MCP 服务。首次相关测试为 88 通过、2 失败：
冲突 V0/V1 引擎异常已安全映射；非法代理字符实际先被 Pydantic 拒绝，测试按真实边界修正。
首次完整测试为 183 通过、1 失败，原因是旧 stdio 工具数量断言固定为 8，已同步发现列表。
最终检查如下，测试通过不代表用户客户端或生产验收完成。

| 实际命令/检查 | 最终结果 |
| --- | --- |
| `uv add 'regex>=2026.9.29,<2027'`、`uv sync --locked` | 成功；锁定 regex 2026.9.29，其他依赖版本未变 |
| `.venv/bin/python -m pytest tests/backend/test_temporal.py tests/backend/test_regular.py -q` | 92 通过，0 失败 |
| `.venv/bin/python -m pytest tests/backend -q` | 184 通过，0 失败 |
| `.venv/bin/python -m pytest tests -q` | 190 通过，0 失败；含 4 项 stdio 与 2 项真实 HTTP 接入测试 |
| `.venv/bin/python -c 'import asyncio; from scripts.mcp_smoke import smoke; print(asyncio.run(smoke(verbose=False)))'` | 独立 SDK stdio：发现 16 工具，16 个标准成功样本，19 个预期错误；另验证无匹配成功及 now 非幂等注解 |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 42 个文件通过 |
| `uv build` | sdist 与 wheel 成功 |
| `git diff --check`、新增文件空白/末尾换行检查、Markdown 本地链接与围栏检查 | 通过；9 份本次文档链接/围栏检查 |
| 测试资源清理 | 测试自有 MCP 服务/Worker 已退出，HTTP fixture 验证端口释放；未关闭共享服务 |

测试覆盖显式单位、负数与纳秒往返、floor 余数、范围边界、历史秒级 UTC 偏移、时区歧义、
不存在时间、真实经过时间差、10 个模板、Unicode、零宽与命名/重复捕获、字面量替换、
引擎实际超时、匹配/节点/输入/输出上限。独立客户端核对发现、输入输出 schema、错误标记、
日志不含敏感标记、stdio 输出纪律与 HTTP 传输边界；沿用已有取消、并发、kill/wait 测试。

图谱核对采用 Verify 层级，最终 generation `2026-10-13T07:36:52Z`。
核对注册、Worker 调度和双向调用关系，并检查所有证据路径覆盖；代码为 metadata_match、无已记录问题。
docs/scripts/tests/e2e 被图谱主动排除，已直接检查本次内容与差异，并以真实客户端测试补足。
图谱覆盖仅为 best-effort，不作为完整性证明。

用户桌面客户端、原生 Windows、部署环境时区数据库和生产环境未验证。
无需数据库、外部业务调用、密钥或系统共享服务重启；用户验收前不推进下一阶段。
最终只读资源检查发现开发前已启动的 `uv`/Python 服务 PID 1229356/1229359，
启动时间 2026-10-13 14:34:41（Asia/Shanghai），监听 127.0.0.1:8081。
该既有服务保留，未代为关闭或重启；其旧进程需重启才能加载新注册表。

## 用户验收

本次自动化无需用户额外执行命令。用户自己的客户端验收可按以下顺序进行：

1. `uv sync --locked`：写入本地虚拟环境，可能下载锁定依赖。
2. 如使用上述既有 8081 服务，先在原终端 Ctrl+C 结束，再执行 `.venv/bin/python main.py`
   加载新增工具；这是本机服务进程操作，无数据库/外部写入。验收后 Ctrl+C 关闭；stdio 客户端使用 `--stdio`。
3. 使用 [工具契约](../api/时间与正则工具.md) 的样本调用 regex_templates、regex_match 和时间工具。

第 2/3 步仅为本机 MCP 服务与客户端调用，无数据库写入或外部业务请求。
验证模板发现、自定义表达式与文本返回结果、无匹配、非法表达式、单位和时区选择。

## 批量测试调用脚本扩展

用户后续授权“更新测试调用的文件，尽可能多的测试用例”。保留 scripts/test_call.py 连接既有本机 HTTP
且不管理服务的职责，新增分组用例文件，共320项：格式化118、时间114、正则88；
其中150个成功样本、170个预期错误，覆盖全部16个工具。
除正常样本外包含顶层/request字段校验、重复键/字段、编码、空文本、精度、夏令时、10种模板的
正例/反例/空文本、自定义正则、捕获历史、零宽、字面量替换、引擎超时和默认资源限额。
成功响应验证 schema/content 与关键结果；失败后继续汇总，预期错误正确传播视为通过。
工具筛选、分组、只列用例、结果预览和本机端口覆盖见 HTTP 接入说明。
调用脚本不调用站点、数据库或外部AI；不生成文件、写入数据或自动重启服务。

此轮实际验证：

| 命令/检查 | 结果 |
| --- | --- |
| `.venv/bin/python scripts/test_call.py --list` | 320项；16工具，格式化118、时间114、正则88 |
| `--group regex --list` / `--tool time_difference --list` | 分别88项 / 11项；不连接服务 |
| `.venv/bin/python -m pytest tests/e2e/test_mcp_http.py -q` | 4通过、0失败；真实临时端口运行完整CLI，320项全部通过；另验证错误预期被识别且继续执行 |
| `.venv/bin/python -m pytest tests/backend -q` | 184通过、0失败 |
| `.venv/bin/python -m pytest tests -q` | 192通过、0失败 |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 46文件通过 |
| `git diff --check`、文档本地链接/围栏、新增用例文件空白检查 | 通过 |

首次320项调用为313通过、7失败，原因是用例预期未对齐既有Header空值规范化和Cookie/HTML
UNSUPPORTED_INPUT 分类；已按契约与源码校正用例，未改变业务实现或放宽断言。
预期错误依旧必须核对具体错误分类，不以任何失败均视为通过。
SDK和JSON Schema异常仅打印异常类型，受控检查错误输出安全说明；完整结果预览需显式启用。
脚本的数据矩阵按领域拆分，每文件少于400行；较长构造函数仅组合声明式样本，不包含业务解析规则。
本轮范围为调用脚本、用例文件、HTTP客户端回归和相关说明；此前未提交的时间/正则实现保留。
未增加或升级依赖，未提交/推送。测试fixture关闭自有服务并核对端口，既有8081服务保留。
