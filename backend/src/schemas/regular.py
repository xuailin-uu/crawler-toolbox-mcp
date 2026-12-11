from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.src.schemas.temporal import StrictInput

TemplateId = Literal[
    "email",
    "http_url",
    "ipv4",
    "cn_mobile",
    "integer",
    "decimal",
    "date_iso",
    "time_24h",
    "han",
    "identifier",
]
Flag = Literal["ignorecase", "multiline", "dotall", "verbose", "ascii"]


class TemplatesInput(StrictInput):
    pass


class RegexOptions(StrictInput):
    text: str
    pattern: str | None = Field(
        default=None,
        max_length=8192,
        description="与 template 二选一；regex VERSION0 正向模式，不承诺与 re 完全等价。",
    )
    template: TemplateId | None = None
    flags: list[Flag] = Field(default_factory=list, max_length=5)
    max_matches: int = Field(default=100, ge=1, le=10000)
    timeout_seconds: float | None = Field(default=None, gt=0, le=10)

    @model_validator(mode="after")
    def check_options(self):
        if (self.pattern is None) == (self.template is None):
            raise ValueError("Choose exactly one expression source")
        if len(set(self.flags)) != len(self.flags):
            raise ValueError("Repeated flags")
        return self


class RegexInput(RegexOptions):
    mode: Literal["search", "fullmatch", "finditer"] = "finditer"


class ReplaceInput(RegexOptions):
    replacement: str = Field(description="纯字面量替换；反斜杠和组引用不展开，不执行回调。")


class RegexTemplate(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: TemplateId
    name: str
    pattern: str
    example: str
    scope: str
    recommended_mode: Literal["fullmatch"] = "fullmatch"


class TemplatesResult(BaseModel):
    engine: Literal["regex.VERSION0"] = "regex.VERSION0"
    templates: list[RegexTemplate]


class RegexMatch(BaseModel):
    text: str
    start: int
    end: int
    groups: list[str | None]
    named_groups: dict[str, str | None]
    # Preserve repeated captures, including duplicate group names supported by regex.
    captures: list[list[str]]


class RegexResult(BaseModel):
    engine: Literal["regex.VERSION0"] = "regex.VERSION0"
    pattern: str
    mode: Literal["search", "fullmatch", "finditer", "replace"]
    matched: bool
    count: int
    matches: list[RegexMatch]
    replaced_text: str | None = None
