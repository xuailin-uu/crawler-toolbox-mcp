# 编码、摘要与 HMAC 工具

新增 5 个工具，共 24 个。仅处理输入数据，不访问文件、网络或执行代码。
调用参数均为 `{"request": {...}}`。编码没有保密性；摘要和 HMAC 不提供解密。
错误采用 MCP `isError=true`，含安全错误码，不回显输入、密钥或内部异常。

## 字节契约

`ByteValue` 是 `{"data":"...","encoding":"utf-8"}`。
`encoding` 必须显式指定：`utf-8`、`latin-1`、`utf-16-be`、`utf-16-le`、`hex`、`base64`、`base64url`。
字符编码表示将文本编码为字节；后三种表示解码输入为字节。空数据合法。
无自动 UTF16 字节序推断，不自动添加或删除 BOM；BOM 当作普通数据保留。
Latin1 不截断超出范围字符。非法 Unicode、孤立代理、非法文本字节均拒绝。
字节表示不接受空白。Hex 允许大小写，必须偶数长度，无 `0x` 前缀。
ByteValue 中的 Base64/Base64URL 必须使用规范 padding，拒绝混合字母表、无效尾位或多余 `=`。

## codec_encode

输入：`value: ByteValue`、`format: base64|base64url|hex|url`。
`padding: required|omitted` 默认 required，仅 Base64 系列可选择 omitted。
`format=url` 必须指定 `url_mode: component|form`；其他格式禁止指定 url_mode。
URL 仅编码一个组件，不解析或重建完整 URL；不保留 `/`、`?`、`&` 等分隔符。
component 将空格编码为 `%20`；form 将空格编码为 `+`；实际加号均为 `%2B`。

```json
{"name":"codec_encode","arguments":{"request":{"value":{"data":"中文","encoding":"utf-8"},"format":"base64"}}}
```

结果：`data="5Lit5paH"`、`encoding="base64"`、`byte_length=6`、`padding="required"`、
`url_mode=null`、`warnings=[]`。byte_length 是参与转换的原始字节数。

字符编码示例：选择 value.encoding=utf-16-le，得到该编码下的 Hex/Base64 字节表示；
再用 codec_decode 和 output_encoding=utf-16-le 还原文本。解码保持原始字节，不自动转码。

## codec_decode

输入：`data`、`format`、显式 `output_encoding`（ByteValue 的全部编码可选），
以及与 encode 相同的 padding/url_mode 选项。
required 要求规范完整 padding；omitted 要求完全不含 `=`，不会默默同时接受两种策略。
URL 输入必须 ASCII，所有 `%` 后须有两位十六进制数字，只解码一次。
component 保留 `+`；form 将其解释为空格；不合并重复参数、不把字符串当作完整 URL 解析。
输出文本无法无损解码时为 INVALID_INPUT；调用者可显式选择 hex/base64/base64url 获取字节。

```json
{"name":"codec_decode","arguments":{"request":{"data":"_w","format":"base64url","padding":"omitted","output_encoding":"hex"}}}
```

结果 data 为 `ff`，byte_length 为 1。结果的 encoding 是输出编码；padding 描述输出表示，
文本/Hex 输出为 null，Base64 输出固定 required；url_mode 记录输入 URL 解码语义。

## hash_digest

输入：`value: ByteValue`、`algorithm` 默认 sha256、`output_format` 默认 hex（可选 base64/base64url），
`allow_legacy` 默认 false。

算法白名单：md5、sha1、sha224、sha256、sha384、sha512、sha3_224、sha3_256、sha3_384、
sha3_512、ripemd160、sm3。md5/sha1/ripemd160 要求 allow_legacy=true，并返回兼容用途告警。
SHA3 是 FIPS 202 标准 SHA-3，不能代替 CryptoJS 的 Keccak；首批不提供 Keccak。
SM3、RIPEMD160 依赖运行时 OpenSSL/provider；不可用时为 UNSUPPORTED_INPUT，不自动换算法。
限制环境可能阻止旧算法；不会绕过运行时安全策略。

```json
{"name":"hash_digest","arguments":{"request":{"value":{"data":"abc","encoding":"utf-8"},"algorithm":"sha256"}}}
```

返回 algorithm、output_format、digest、byte_length（摘要字节数）、warnings。
上述 SHA256 为 `ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad`。
输出 Base64 系列总是包含所需 padding；Hex 固定小写。

## hmac_compute / hmac_verify

compute 复用摘要输入，加 `key: ByteValue`；verify 再加 `signature`。
支持同一算法白名单和旧算法开关。密钥显式提供且解码后不能为空；不能把缺失密钥当空字符串。
首批不提供部署密钥引用，原始密钥会进入客户端和模型上下文；服务不回显、持久化或缓存密钥。
verify 的 output_format 指定 signature 的编码；签名严格按 Hex/Base64/Base64URL 解码。
校验使用 `hmac.compare_digest`，不支持截断认证值。
合法签名不匹配（含错误长度、空签名）是成功结果 verified=false；编码非法则为 INVALID_INPUT。
compute 结果同摘要；verify 仅返回 algorithm、verified、warnings，不返回计算出的认证值或密钥。

```json
{"name":"hmac_verify","arguments":{"request":{"value":{"data":"Hi There","encoding":"utf-8"},"key":{"data":"0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b0b","encoding":"hex"},"algorithm":"sha256","signature":"b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"}}}
```

上述 RFC 4231 公开测试向量返回 verified=true；测试密钥仅用于验证。

## 限制、错误和依据

沿用配置上限：完整 request JSON UTF-8 默认 131072 字节（包括密钥和签名），完整结果默认
1048576 字节，Worker 默认 5 秒/256 MiB/并发 2；父进程超时或取消会终止并回收 Worker。
字段错误、非法编码、空密钥：INVALID_INPUT；未启用旧算法或运行时不支持：UNSUPPORTED_INPUT；
输入/输出超限：INPUT_LIMIT/OUTPUT_LIMIT；计算超时、满载与进程资源限制沿用 TIMEOUT/BUSY/RESOURCE_LIMIT。
不截断结果、不忽略非法字符、不缓存输入输出。应用日志仅记操作、请求标识、状态及耗时。

采用 Python 3.12 标准库，无新增依赖。实际验证 Python 3.12.3；下列 3.12 系列在线文档随补丁版更新，
不是本地已安装版本证明：

- [Base64](https://docs.python.org/3.12/library/base64.html)、[字符编码](https://docs.python.org/3.12/library/codecs.html)。
- [URL quoting](https://docs.python.org/3.12/library/urllib.parse.html)。
- [hashlib](https://docs.python.org/3.12/library/hashlib.html)、[HMAC 与恒定时间比较](https://docs.python.org/3.12/library/hmac.html)。
- [RFC 4231](https://www.rfc-editor.org/rfc/rfc4231)、[RFC 2202](https://www.rfc-editor.org/rfc/rfc2202)。
- [CryptoJS 兼容区别](https://cryptojs.gitbook.io/docs)：SHA3 名称与密码封装不代表本阶段支持其全部格式。

本阶段不包含 Fernet、AES、SM4、ChaCha20 或旧密码加解密；后续单独定义契约与验收。
