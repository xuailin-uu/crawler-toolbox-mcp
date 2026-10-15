# 文档索引

当前主计划为 [006.cURL兼容过滤/plan.md](006.cURL兼容过滤/plan.md)，扩展现有请求转换工具的默认兼容过滤。
此前 [005.加解密与密钥/plan.md](005.加解密与密钥/plan.md) 新增五个 Fernet、AES-GCM 与密钥工具。
此前 [004.编码摘要与HMAC/plan.md](004.编码摘要与HMAC/plan.md) 新增五个离线编码、摘要和 HMAC 工具。
此前 [003.请求转换/plan.md](003.请求转换/plan.md) 新增三个离线请求解析与转换工具。
此前 [002.时间与正则/plan.md](002.时间与正则/plan.md) 新增 5 个时间工具与 3 个正则工具。
此前 [001.格式化/plan.md](001.格式化/plan.md) 覆盖 8 个格式化工具及 stdio/本机 HTTP 接入。
下一阶段须在用户验收后另行确定，不按参考资料自动推进。

- [参考资料.md](参考资料.md)：用户已有设计资料，保留原文。当前从正则末段开始，章节 1–9 的主体缺失。
- [架构与依赖依据](architecture/离线格式化架构.md)。
- [工具契约与调用样本](api/格式化工具.md)。
- [请求转换工具契约](api/请求转换工具.md)：参数白名单、RequestSpec、转换拒绝与告警。
- [编码摘要与 HMAC 契约](api/编码摘要与HMAC工具.md)：编码规则、算法、校验与敏感数据边界。
- [加解密与密钥契约](api/加解密与密钥工具.md)：TTL、AAD、nonce 分配与密钥使用限制。
- [时间与正则工具契约](api/时间与正则工具.md)：时间精度/时区、10 个模板和自定义表达式。
- [本地开发与检查](development/本地开发.md)。
- [stdio 客户端部署](deployment/stdio接入.md)。
- [本机 Streamable HTTP 接入](deployment/http接入.md)。
- [后端说明](../backend/README.md) 与 [资源配置](../backend/config/README.md)。

仅有本次实际实现和验证过的能力被列为完成；参考资料中的其他功能不代表已实现。
