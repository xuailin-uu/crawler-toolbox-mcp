# stdio 接入

stdio 为可选模式；启动时添加 `--stdio`，客户端拥有服务进程与协议管道，不监听 TCP。
当前默认入口为 [本机 Streamable HTTP](http接入.md)。
Linux/WSL 环境使用项目 `.venv/bin/python` 与 `main.py` 的绝对路径，配置示例见根 README。
也可用安装后的 `crawler-toolbox-mcp` 入口；入口和包发现已纳入本地构建。

先执行根目录 `uv sync --locked`（本地环境写入、依赖下载），再执行
`.venv/bin/python scripts/mcp_smoke.py`（只调用本地离线服务，自动启动/关闭），即可检查 SDK 接入。
无需数据库初始化、密钥、迁移、外部业务调用或系统服务重启。
这两步已经在本次开发环境执行；除用户自己的客户端接入验收外，无需用户额外执行命令。

不要把 stdio 输出接入普通日志。启动警告/应用日志位于 stderr，输入和结果不写日志。
需要调整资源时在 MCP 客户端 `env` 中设置 [TOOLBOX 变量](../../backend/config/README.md)。
默认上限在 initialize instructions 中公布，业务超限返回明确工具错误。

测试服务由测试客户端退出时关闭；单独终端启动的服务由该终端拥有者关闭。
stdio 测试不保留常驻服务。原生 Windows、公网 TLS/鉴权/代理部署未验证；
本机 HTTP 模式的监听与 Origin 边界已单独实现和验证，见 HTTP 接入说明。
