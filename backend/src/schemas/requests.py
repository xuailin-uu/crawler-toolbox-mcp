"""Offline request representation; ordered fields never collapse duplicates."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.src.schemas.formatting import WarningItem


class ParseRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str


class ConvertRequestInput(ParseRequestInput):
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
