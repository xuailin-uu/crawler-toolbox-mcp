from backend.src.schemas.regular import RegexTemplate

# Syntax examples only; no network, existence, deliverability or identity checks.
TEMPLATES = (
    RegexTemplate(
        id="email",
        name="邮箱",
        pattern=r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+",
        example="reader@example.test",
        scope="常见 ASCII 邮箱形状；不覆盖完整 RFC，不检查投递能力。",
    ),
    RegexTemplate(
        id="http_url",
        name="HTTP/HTTPS URL",
        pattern=r"https?://[^\s/?#]+(?:[/?#][^\s]*)?",
        example="https://example.test/path?q=1",
        scope="小写 scheme 的粗略 URL 形状；不校验主机、端口、转义或可访问性。",
    ),
    RegexTemplate(
        id="ipv4",
        name="IPv4",
        pattern=r"(?:(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])\.){3}(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])",
        example="192.0.2.1",
        scope="0–255 四段地址，不允许多位前导零；不检查地址可路由性。",
    ),
    RegexTemplate(
        id="cn_mobile",
        name="中国大陆手机号",
        pattern=r"1[3-9][0-9]{9}",
        example="13800000000",
        scope="11 位常见号码形状，不覆盖实时号段分配，不验证身份或号码存在。",
    ),
    RegexTemplate(
        id="integer",
        name="整数",
        pattern=r"[+-]?[0-9]+",
        example="-42",
        scope="ASCII 十进制有符号整数，允许前导零。",
    ),
    RegexTemplate(
        id="decimal",
        name="小数",
        pattern=r"[+-]?[0-9]+\.[0-9]+",
        example="-12.50",
        scope="小数点两侧均有数字；不含指数、NaN 或 Infinity。",
    ),
    RegexTemplate(
        id="date_iso",
        name="日期",
        pattern=r"[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])",
        example="2026-10-13",
        scope="YYYY-MM-DD 形状；不检查月份天数或闰年。",
    ),
    RegexTemplate(
        id="time_24h",
        name="24 小时时间",
        pattern=r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]",
        example="23:59:59",
        scope="HH:MM:SS；无小数、时区或闰秒。",
    ),
    RegexTemplate(
        id="han",
        name="中文片段",
        pattern=r"[\u4e00-\u9fff]+",
        example="中文文本",
        scope="仅基本 CJK 统一汉字区，不含扩展区、标点或其他文字。",
    ),
    RegexTemplate(
        id="identifier",
        name="标识符",
        pattern=r"[A-Za-z_][A-Za-z0-9_]*",
        example="item_01",
        scope="ASCII 字母或下划线开头；不检查语言关键字。",
    ),
)
