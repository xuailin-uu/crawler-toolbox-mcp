# 004 编码、摘要与 HMAC：实施与验收

2026-10-14，用户明确授权首批功能实现。开始时 develop 跟踪 origin/develop，ahead 5，工作区干净。
本阶段新增 codec_encode、codec_decode、hash_digest、hmac_compute、hmac_verify，共 24 个工具。
沿用离线 Worker、错误映射、安全校验与 MCP 传输；不自动进入加解密阶段。
不发送请求、不读取输入引用的文件、不执行输入代码、不持久化或缓存密钥。

## 契约与实现

先定义 ByteValue、编码/摘要/HMAC 输入输出，再注册和分发工具。
schemas/codecs 定义严格契约；services/codecs 处理字节、URL 与文本表示；services/digests
处理摘要、HMAC 与恒定时间校验；registry/processing/server 仅接入已有流程。
源码文件均小于 400 行。函数按编码、算法策略、计算、校验职责拆分。

支持 Base64、Base64URL、Hex、URL component/form 单次转换；字符编码显式限定 UTF-8、Latin1、
UTF-16BE/LE。拒绝空白、混合字母表、多余 padding、非零尾位、非法百分号与有损字符转换。
无法作为文本解码时，调用者可显式输出 Hex/Base64，不自动猜测编码或替换非法字节。

摘要/HMAC 算法为 MD5、SHA1、SHA224/256/384/512、标准 SHA3-224/256/384/512、RIPEMD160、SM3。
MD5/SHA1/RIPEMD160 必须显式 allow_legacy=true；SM3/RIPEMD160 使用运行时提供者，不承诺跨环境存在。
HMAC 拒绝空密钥，不回显密钥；合法但不匹配的认证值返回 verified=false，格式错误使用工具错误。
输入限制覆盖完整 request（含密钥、签名）；超时、取消、并发和进程回收沿用原有执行层。

首批不包含 Keccak、AES/SM4/ChaCha20、Fernet、密钥生成或旧算法加解密。
用户给出的未知来源密文与 HMAC 未作为已确认向量；采用公开摘要向量与 RFC 4231/RFC 2202。
参数、调用样本、错误和官方文档见 [工具契约](../api/编码摘要与HMAC工具.md)。

## 环境与验证

未新增依赖，未改动 pyproject.toml/uv.lock；使用项目 .venv、Python 3.12.3 和标准库。
实际版本：FastMCP 2.14.7、MCP SDK 1.30.0、Pydantic 2.14.1、pytest 8.4.2、Ruff 0.14.14。
本机 hashlib 提供 SM3/RIPEMD160；测试同时模拟缺失 provider 并验证安全 UNSUPPORTED_INPUT。
官方 Python 3.12 在线文档仅作系列语义依据，动态补丁版本不代表本机实际版本。

首次相关测试收集遇到 pytest 保留参数名 request；已改名为 payload。
首次 Ruff 检查发现导入顺序和长行；已修正。没有业务向量失败。

| 实际命令/检查 | 结果 |
| --- | --- |
| `.venv/bin/python -m pytest tests/backend/test_codecs.py -q` | 75 通过、0 失败 |
| `.venv/bin/python -m pytest tests/backend -q` | 312 通过、0 失败 |
| `.venv/bin/python -m pytest tests -q` | 320 通过、0 失败，72.32 秒 |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 57 个文件通过 |
| `uv build` | sdist/wheel 成功，仅本地构建 |
| `.venv/bin/python scripts/test_call.py --group codecs --list` | 49 项，仅列出，不连接服务 |
| `git diff --check` 与 9 份变更 Markdown 的本地链接/JSON样本/围栏/空白检查 | 通过 |

已检查 wheel 包含三个新增 schema/service 模块。未配置独立类型检查器，未执行或宣称类型检查通过。

新增单元测试覆盖公开摘要向量、RFC HMAC 向量、12 种 HMAC 算法、篡改/错误密钥、中文、空值、
非法字符、字节序、URL 单次与加号语义、Base64 规范尾位、输入/输出限额及成功/失败敏感日志。
独立客户端样本新增 5 个标准成功和 6 个预期错误；另检查 HMAC 不匹配为正常结果、成功调用密钥不泄露。
HTTP CLI 共 387 项，其中编码组 49 项；只连接测试 fixture 的本机临时服务。
完整测试含 4 项 stdio 和 4 项本机真实 HTTP 测试，387 项 HTTP CLI 全部通过（170 成功、217 预期错误）。
独立 stdio SDK 发现24工具、24标准成功、28预期错误，另验证未匹配和密钥成功调用脱敏。
完整回归后进程检查未发现项目 MCP 服务或 Worker；测试 fixture 检查临时端口释放。
本次启动的服务、客户端与子进程均已结束，没有需用户清理的本次资源。

图谱采用 Verify 层级，generation=2026-10-13T07:36:52Z。
注册/Worker 调用链经 graph 核对；覆盖报告显示新增文件 not_tracked、已有修改 metadata_changed，
docs/scripts/e2e 排除索引。已直接阅读当前源码、差异和资料并执行测试，不宣称旧图谱覆盖本次全部代码。

## 用户客户端验收

自动化验证无需用户额外执行命令。用户自己的客户端和部署环境尚未验收；不自动推进加解密。
如客户端连接已启动的旧 HTTP 服务，需在原终端 Ctrl+C 后运行 `.venv/bin/python main.py` 加载代码，
再从 [契约](../api/编码摘要与HMAC工具.md) 调用新工具，并检查标准 SHA3、padding、HMAC 错误与不匹配结果。
这些是本机进程/MCP 操作，不写数据库、不调用外部服务；验收后关闭自己启动的服务。
stdio 客户端重连可启动新代码。实现阶段未提交、推送、发布或操作既有共享服务。
后续用户明确授权提交变更，按工具实现与测试、契约与验收文档两项职责进行本地提交；不推送、不发布。
