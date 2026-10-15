"""Offline request representation; ordered fields never collapse duplicates."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.src.schemas.formatting import WarningItem


class ParseRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str


class CurlInput(ParseRequestInput):
    mode: Literal["compatible", "strict"] = Field(
        default="compatible", description="兼容模式过滤附属选项并告警；strict 保留原有拒绝边界。"
    )
    dialect: Literal["auto", "posix", "cmd", "powershell"] = "auto"
    decode_html_entities: bool = Field(
        default=False, description="显式单次 HTML 实体解码，会改变原文。"
    )


class ConvertRequestInput(CurlInput):
    source: Literal["curl", "requests"]
    target: Literal["curl", "requests"]


class RequestField(BaseModel):
    name: str
    value: str | None


class RequestBody(BaseModel):
    kind: Literal["none", "text", "file_reference"] = "none"
    value: str | None = None
    encoding: Literal["utf-8"] = "utf-8"
    option: str | None = None


class RequestSpec(BaseModel):
    version: Literal[1] = 1
    source: Literal["curl", "requests"]
    original: str
    method: str
    url: str
    query: list[RequestField] = Field(default_factory=list)
    headers: list[RequestField] = Field(default_factory=list)
    body: RequestBody = Field(default_factory=RequestBody)


class RequestResult(BaseModel):
    spec: RequestSpec
    target: Literal["curl", "requests"] | None = None
    text: str | None = None
    warnings: list[WarningItem] = Field(default_factory=list)
    mode: Literal["strict", "compatible"] = "strict"
    filtered_options: list[str] = Field(
        default_factory=list, description="被过滤的选项名，不回显参数值。"
    )
