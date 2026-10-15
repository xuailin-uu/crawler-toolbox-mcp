# 006 cURL 兼容过滤：实施与验收

2026-10-14，用户要求过滤 cURL 附属选项，保留原生输入，通过接口查看转换结果。
开始时 develop 与 origin/develop 同步；只有用户正在修改的 test_sellfox_conversion.py 未跟踪。
保留该脚本 ORIGINAL，不把输入改为整理后的样本；不启动业务请求，不读取正文引用的文件。

## 范围与实现

parse_curl/convert_request 默认 mode=compatible，可选 strict 保留既有边界。
新增方言选择、显式单次实体解码、结果 mode/filtered_options；所有参数通过 SDK schema 暴露。
curl_syntax 静态处理常见抓包引号/续行及 ANSI-C 字节；curl_compat 按已登记选项参数数量过滤附属功能，
curl_request 继续处理核心 method/url/header/body，业务层不依赖 MCP 会话。
返回清单只含选项名称，附语义变化告警；完整原始输入仍保留，不能把过滤视为等价传输。

附属选项目录来自 cURL 8.23.0 官方手册，332 个名称，项目内固定 JSON，无运行时下载。
兼容过滤实现仅新增标准库静态处理；不执行 shell、Python、cURL 或外部请求。
正文结构、文件、多请求、未知参数数量及动态 shell 无法可靠还原时仍拒绝。
详见 [契约](../api/请求转换工具.md)。

原独立测试脚本改为 HTTP Client，维持 50 行以内；ORIGINAL 不改写，令牌/签名预览脱敏。
默认连接既有 8081，TOOLBOX_TEST_PORT 可选择另一个本机端口；调用失败退出码 1，成功为 0。
代码中的 URL 仅作转换数据，不是请求发送目标。脚本含用户本地输入，不作为公开测试向量。

## 验证

实际环境沿用 Python 3.12.3、FastMCP 2.14.7、MCP SDK 1.30.0、Pydantic 2.14.1。
相关测试最终 128 通过、0 失败，覆盖原 strict 的 53 项和兼容模式 75 项。
首次 ANSI-C 新用例发现词法分支 fall-through，已修正后全部通过；首次 Ruff 长行已修正。
先前相关 HTTP 回归 124 通过，新增最终 ANSI-C 边界后另执行完整回归。
最终完整回归 `.venv/bin/python -m pytest tests -q`：459 通过、0 失败，90.85 秒。
其中 450 后端、9 e2e；独立 stdio 发现 29 工具、29 标准成功、38 预期错误，
标准转换样本直接包含 -L/--compressed/CMD 续行，工具输入输出 schema 与错误传播通过。
真实本机 HTTP 增加兼容/strict 对照和双向字段保留；CLI 438/438 通过，183 成功、255 预期错误。
`.venv/bin/ruff check backend tests scripts main.py` 通过；
`.venv/bin/ruff format --check backend tests scripts main.py`：68 个文件通过。
`uv build` 生成 sdist/wheel 成功，已核对 wheel 包含 curl_syntax、curl_compat 和 curl_options.json。
`git diff --check` 通过；8 份 Markdown 的围栏、48 本地链接和 7 JSON 样本检查通过。
脚本最终 47 行，未修改 ORIGINAL；未配置或宣称独立类型检查。

用户 ORIGINAL 已通过临时真实 HTTP MCP 服务完成 curl→requests→curl，过滤清单为 --location；
原文直接输入，没有改写，没有执行业务请求。临时服务关闭且端口释放，既有 8081 不重启或关闭。
图谱 generation=2026-10-13T07:36:52Z；有关新增代码不在旧图谱中，docs/scripts/e2e 排除索引，
已读取当前源码并对实际注册、Worker 和协议调用作验证，不宣称旧图谱完整覆盖新实现。

## 用户后续操作

本次测试服务自动清理。既有 8081 为用户服务，加载新代码需由拥有者在原终端 Ctrl+C 后
运行 `.venv/bin/python main.py`；随后 `.venv/bin/python scripts/test_sellfox_conversion.py` 查看实际结果。
两步仅操作本机进程/MCP，不写数据库、不调用业务网站。
不自动提交、推送、发布或扩展到请求发送能力。

用户后续运行生成的 t1.py 遇到 ModuleNotFoundError: requests，已通过
`uv add --group dev 'requests>=2.32,<3'` 增加本地客户端运行依赖并更新 uv.lock。
锁定 Requests 2.34.2、charset-normalizer 3.5.2、urllib3 2.8.0，原有依赖版本未改变。
仅验证 uv 项目环境可导入 Requests，没有执行 t1.py 或调用业务接口。

2026-10-15 用户明确授权本地提交，按兼容过滤实现与测试、客户端依赖、文档验收三项职责分批。
用户本地 t1.py 与 test_sellfox_conversion.py 含实际请求输入，保留工作区，不纳入提交。
提交前再次核对暂存路径与差异，不推送、不发布。
