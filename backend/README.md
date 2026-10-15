# 后端

`src/api` 注册工具、做安全参数校验并适配 MCP 错误；`src/services` 负责离线处理；
`src/schemas` 定义输入输出；`src/core` 管理配置、异常和工作进程；`src/utils` 复用限制与渲染。

在项目根目录使用 `uv sync --locked` 安装到 `.venv`，再用项目解释器启动：

```bash
.venv/bin/python main.py
```

安装后的命令 `.venv/bin/crawler-toolbox-mcp` 调用同一入口。
服务默认 Streamable HTTP，监听 `127.0.0.1:8081`，路径 `/streamable`。
通过 `.venv/bin/python scripts/test_call.py` 调用已经启动的 HTTP 服务。
如需 stdio，入口添加 `--stdio`；stdin/stdout 由客户端管理，普通运行日志写 stderr。请勿向 stdin 粘贴待格式化数据；
调用样本见 [格式化 API](../docs/api/格式化工具.md)、[时间与正则 API](../docs/api/时间与正则工具.md)
与 [独立客户端](../scripts/mcp_smoke.py)。

资源变量在服务创建时读取，见 [配置](config/README.md)。不自动加载 `.env`，不读取输入引用的文件。
工作进程使用 Linux/WSL 的 `resource` 模块设定内存与 CPU 上限；当前未承诺原生 Windows 支持。
父进程负责 wall-clock 超时、MCP 取消、并发拒绝和工作进程回收。
HTTP 配置及监听/鉴权边界见 [接入说明](../docs/deployment/http接入.md)。

请求转换工具已接入同一 Worker：parse_curl、parse_requests、convert_request。
默认 cURL 兼容模式过滤附属选项并返回清单/告警，可选 strict 保留原有拒绝边界。
支持范围和拒绝条件见 [请求转换契约](../docs/api/请求转换工具.md)。

编码/摘要/HMAC 同样经过 Worker：codec_encode、codec_decode、hash_digest、hmac_compute、hmac_verify。
字节语义、算法与限制见 [工具契约](../docs/api/编码摘要与HMAC工具.md)。无新增依赖或密钥存储。

加解密阶段新增 generate_key、fernet_encrypt、fernet_decrypt、aes_gcm_encrypt、aes_gcm_decrypt。
cryptography 50.0.2 已声明为直接依赖；原始密钥不存储，仅保留本实例 AES 指纹/nonce 计数。
AES 加密密钥须在同一运行实例生成，重启后须换新密钥；旧密钥可以解密。
参数、TTL、AAD 与限制见 [加解密契约](../docs/api/加解密与密钥工具.md)。
