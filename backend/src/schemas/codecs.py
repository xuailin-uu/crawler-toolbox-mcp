from typing import Literal

from pydantic import BaseModel, Field, model_validator

from backend.src.schemas.temporal import StrictInput

TextEncoding = Literal["utf-8", "latin-1", "utf-16-be", "utf-16-le"]
Representation = Literal["base64", "base64url", "hex", "url"]
ByteEncoding = Literal["utf-8", "latin-1", "utf-16-be", "utf-16-le", "hex", "base64", "base64url"]
Algorithm = Literal[
    "md5",
    "sha1",
    "sha224",
    "sha256",
    "sha384",
    "sha512",
    "sha3_224",
    "sha3_256",
    "sha3_384",
    "sha3_512",
    "ripemd160",
    "sm3",
]


class ByteValue(StrictInput):
    data: str = Field(repr=False, description="文本或严格编码的字节；不读取文件。")
    encoding: ByteEncoding = Field(description="显式指定字节解释；Base64 必须含所需 padding。")


class CodecOptions(StrictInput):
    format: Representation
    padding: Literal["required", "omitted"] = "required"
    url_mode: Literal["component", "form"] | None = None

    @model_validator(mode="after")
    def check_modes(self):
        if (self.format == "url") != (self.url_mode is not None):
            raise ValueError("URL requires an explicit mode")
        if self.format not in ("base64", "base64url") and self.padding != "required":
            raise ValueError("Padding only applies to Base64")
        return self


class EncodeInput(CodecOptions):
    value: ByteValue


class DecodeInput(CodecOptions):
    data: str = Field(repr=False)
    output_encoding: ByteEncoding = Field(description="文本无法解码时可显式选择 hex/base64。")


class DigestInput(StrictInput):
    value: ByteValue
    algorithm: Algorithm = "sha256"
    output_format: Literal["hex", "base64", "base64url"] = "hex"
    allow_legacy: bool = Field(default=False, description="md5/sha1/ripemd160 仅兼容用途。")


class HmacInput(DigestInput):
    key: ByteValue = Field(repr=False, description="显式密钥；不缓存、不记录、不回显；拒绝空密钥。")


class HmacVerifyInput(HmacInput):
    signature: str = Field(repr=False, description="按 output_format 严格解码的完整认证值。")


class CodecResult(BaseModel):
    data: str
    encoding: str
    byte_length: int
    padding: Literal["required", "omitted"] | None = None
    url_mode: Literal["component", "form"] | None = None
    warnings: list[str] = Field(default_factory=list)


class DigestResult(BaseModel):
    algorithm: Algorithm
    output_format: Literal["hex", "base64", "base64url"]
    digest: str
    byte_length: int
    warnings: list[str] = Field(default_factory=list)


class VerifyResult(BaseModel):
    algorithm: Algorithm
    verified: bool
    warnings: list[str] = Field(default_factory=list)
