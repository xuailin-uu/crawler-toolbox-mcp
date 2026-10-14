# 005 加解密与密钥：实施与验收

2026-10-14，用户确认按 Fernet、AES-GCM 与密钥生成范围实现。
开始时 develop 跟踪 origin/develop，ahead 7，工作区干净。
新增 generate_key、fernet_encrypt、fernet_decrypt、aes_gcm_encrypt、aes_gcm_decrypt，共 29 工具。
不读输入引用文件、不执行输入代码、不发送业务请求；不持久化原始密钥。

## 契约与实现

先定义 crypto schema、结果与 AUTHENTICATION_FAILED，再接入 registry/processing/server。
services/crypto 使用 cryptography 高层 Fernet 与 AESGCM 接口，复用既有严格字节转换。
认证失败不提供明文，非法编码与结构分开报告。Fernet 支持可选 TTL，公开参数不允许模拟当前时间。
AES 封装记录版本、算法、编码、12 字节 nonce、密文尾附 16 字节标签和外部 AAD 规则。
详细参数和样本见 [契约](../api/加解密与密钥工具.md)。

core/nonces 为每个 Runner 管理有界内存账本；只保存实例 HMAC 指纹、时间和计数。
AES 加密只接受本实例随机生成的 AES 密钥，nonce 使用 96 位递增计数。
分配之后的超时、取消、失败与输出超限均不回收计数；重复随机密钥不能重置账本。
有次数、有效期与累计密钥容量上限；不淘汰计数，服务重启后须生成新密钥。
外部/历史密钥仅支持 AES 解密；多实例加密须固定到密钥生成实例，禁止外部复用此密钥加密。
这是本阶段选择的保守分配策略，不宣称有跨实例、重启或外部程序的 nonce 协调。

原始密钥、明文、AAD 和返回结果只在调用执行期间处理；无持久化、消息缓存或后台任务。
HMAC 指纹账本是 nonce 安全状态，不是原始密钥缓存，不跨实例共享。
readOnlyHint/idempotentHint 已与随机结果、TTL 和账本状态对应。

## 依赖与验证

使用 Python 3.12.3、cryptography 50.0.2、FastMCP 2.14.7、MCP SDK 1.30.0。
cryptography 原为间接依赖，此次在 pyproject 声明 `>=50.0.2,<51`，通过 uv 更新锁文件；
已核对对应 50.0.2 官方文档，原有软件包版本未升级。未配置独立类型检查器。

| 实际命令/检查 | 结果 |
| --- | --- |
| `uv add 'cryptography>=50.0.2,<51'` | 更新直接依赖与 uv.lock，现有软件包未升级 |
| `.venv/bin/python -m pytest tests/backend/test_crypto.py tests/backend/test_crypto_boundaries.py -q` | 最终 63 通过、0 失败 |
| `.venv/bin/python -m pytest tests/backend -q` | 加入最后 6 项边界测试前，369 通过、0 失败 |
| `.venv/bin/python -m pytest tests -q` | 最终 383 通过、0 失败，84.71 秒；375 后端与 8 e2e |
| `.venv/bin/ruff check backend tests scripts main.py` | 通过 |
| `.venv/bin/ruff format --check backend tests scripts main.py` | 63 个文件通过 |
| `uv build` | sdist/wheel 构建成功，仅本地；wheel 含全部新增 crypto 模块 |
| `.venv/bin/python scripts/test_call.py --group crypto --list` | 41 项，仅列出，不连接服务 |
| `git diff --check`、9 份 Markdown 围栏/本地链接/JSON 检查 | 通过；48 本地链接、6 JSON 块有效 |

完整测试含独立 SDK stdio：发现 29 工具、29 标准成功、38 预期错误，另验证动态密钥生成、
连续加解密、多个 nonce、错误 AAD、Fernet TTL、工具注解和生成密钥日志脱敏。
HTTP SDK 在测试 fixture 临时端口完成同类流程；另运行批量 CLI，428/428 通过，
177 成功、251 预期错误（crypto 组 41 项）。AES 成功样本生成本实例密钥，不将随机密钥打印到预览。
正常无匹配、MCP 错误标记、输出 schema、stdout 协议纪律、真实 stdio 取消及 HTTP 入口边界均纳入回归。

密码测试使用 Fernet 官方生成/校验向量、NIST CAVS 14.0 的空消息及非空原文/AAD 向量，
验证两个方向的结果，不只做往返。另覆盖篡改、错误密钥/AAD/nonce、TTL 边界及未来 token、
字符与二进制编码、非法参数、输入/输出限额、并发分配、随机重复拒绝、计数/容量/时效限制、
超时/取消/输出超限不回退 nonce、旧实例拒绝加密且仍可解密，以及成功/失败敏感日志。
实际版本另核对 Pydantic 2.14.1、pytest 8.4.2、Ruff 0.14.14；未运行或宣称类型检查通过。
回归后 `/proc` 检查未发现项目 MCP 服务或 Worker；HTTP fixture 确认临时监听端口已释放。
本次启动的服务、工作进程和客户端均已关闭，无待清理资源；没有操作共享服务。

首次 Ruff 检查发现导入和长行，已修正。新增边界测试首次出现 caplog 断言位置错误，
已移回日志测试；不是密码向量或工具执行失败。
另发现 Pydantic Literal[1] 可接受 bool/float，增加整数元数据前置校验和回归样本。

图谱采用 Verify：generation=2026-10-13T07:36:52Z，已核对 Worker 与 process_offline 双向链路。
旧图谱的已修改文件 metadata_changed、新文件 not_tracked，docs/scripts/e2e 排除索引；
依据当前源码、契约、测试和覆盖报告作出判断，不宣称旧索引完整覆盖新实现。

## 用户客户端验收

自动化验证已完成，无需用户额外执行命令。用户自己的桌面客户端与部署环境仍需独立验收；
实现不自动提交、推送、发布或推进下一批功能，也不重启既有共享服务。
stdio 客户端重连可加载新代码；既有 HTTP 进程需要由拥有者停止后以 `.venv/bin/python main.py` 启动新代码。
AES 需在加载新代码后 generate_key，再完成加解密调用；不能沿用重启前的密钥继续加密。
这些操作只启动本机服务、调用本机 MCP，无数据库写入和外部业务调用。

用户后续明确授权“代码变更提交”；按工具实现与测试、契约文档与验收记录两项职责创建本地提交。
提交前逐项检查暂存路径、统计与空白错误；不推送、不发布。
