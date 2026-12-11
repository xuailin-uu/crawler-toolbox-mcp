from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class FormatInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(description="调用者提供的原始文本；不读取文件或发送请求。")


class IndentedInput(FormatInput):
    indent: int = Field(default=2, ge=1, le=8, description="缩进空格数，1–8。")


class JsonInput(IndentedInput):
    mode: Literal["pretty", "compact"] = "pretty"


class HeadersInput(FormatInput):
    line_ending: Literal["lf", "crlf"] = "lf"


class CookiesInput(FormatInput):
    kind: Literal["cookie", "set-cookie"] = Field(description="请求 Cookie 或逐行 Set-Cookie。")


class UrlInput(FormatInput):
    query_mode: Literal["literal", "form"] = Field(
        description="literal 保留 +；form 将 + 解码为空格。均只做一次 UTF-8 解码。"
    )


class TextInput(FormatInput):
    line_ending: Literal["lf", "crlf"] = "lf"
    strip_trailing_spaces: bool = False


class WarningItem(BaseModel):
    code: str
    message: str


class FormatResult(BaseModel):
    format: str
    text: str
    warnings: list[WarningItem] = Field(default_factory=list)
    # Ordered rows preserve duplicate headers/cookies/query parameters; no value-keyed dict.
    items: list[dict[str, str | bool | None]] = Field(default_factory=list)
    input_bytes: int = 0
    output_bytes: int = 0
