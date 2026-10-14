from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.src.schemas.codecs import ByteEncoding, ByteValue
from backend.src.schemas.temporal import StrictInput

KeyEncoding = Literal["hex", "base64", "base64url"]


class CryptoKey(StrictInput):
    data: str = Field(repr=False, description="原始随机密钥的严格字节表示；不接受密码或文件引用。")
    encoding: KeyEncoding


class GenerateKeyInput(StrictInput):
    algorithm: Literal["fernet", "aes-gcm"]
    bits: Literal[128, 192, 256] = 256
    output_encoding: KeyEncoding = "base64url"

    @model_validator(mode="after")
    def check_fernet(self):
        if self.algorithm == "fernet" and (self.bits != 256 or self.output_encoding != "base64url"):
            raise ValueError("Fernet requires a 256-bit Base64URL key")
        return self


class KeyResult(BaseModel):
    algorithm: Literal["fernet", "aes-gcm"]
    bits: int
    key: CryptoKey = Field(repr=False)
    encryption_max_calls: int | None = None
    encryption_ttl_seconds: int | None = None
    warnings: list[str] = Field(default_factory=list)


class FernetEncryptInput(StrictInput):
    key: str = Field(repr=False, description="标准 Fernet Base64URL 密钥，包含 padding。")
    value: ByteValue


class FernetDecryptInput(StrictInput):
    key: str = Field(repr=False)
    token: str = Field(repr=False, description="标准 Fernet token，不套用内部 AES 封装。")
    output_encoding: ByteEncoding
    ttl_seconds: int | None = Field(default=None, ge=0, le=315360000, description="可选 TTL 秒数。")


class FernetResult(BaseModel):
    algorithm: Literal["fernet"] = "fernet"
    token: str = Field(repr=False)
    byte_length: int
    warnings: list[str] = Field(default_factory=list)


class AesEncryptInput(StrictInput):
    key: CryptoKey = Field(repr=False, description="须由同一运行实例 generate_key 生成且未过期。")
    value: ByteValue
    aad: ByteValue = Field(description="显式关联数据；无 AAD 时提供空字节，不保存于密文。")


class AesEnvelope(StrictInput):
    version: Literal[1] = Field(description="内部封装版本；外部协议原始字段也须显式声明布局。")
    algorithm: Literal["aes-gcm"]
    encoding: Literal["base64url"]
    nonce: str = Field(repr=False, description="12 字节 nonce，严格 Base64URL 含 padding。")
    ciphertext: str = Field(repr=False, description="密文后附完整 16 字节认证标签。")
    tag_bytes: Literal[16]
    aad_mode: Literal["external"] = Field(description="AAD 不保存，解密须另行提供相同字节。")

    @field_validator("version", "tag_bytes", mode="before")
    @classmethod
    def integer_metadata(cls, value):
        if type(value) is not int:
            raise ValueError("Envelope metadata must be integer literals")
        return value


class AesDecryptInput(StrictInput):
    key: CryptoKey = Field(repr=False)
    envelope: AesEnvelope
    aad: ByteValue
    output_encoding: ByteEncoding


class AesResult(BaseModel):
    envelope: AesEnvelope
    byte_length: int
    warnings: list[str] = Field(default_factory=list)


class PlaintextResult(BaseModel):
    algorithm: Literal["fernet", "aes-gcm"]
    data: str = Field(repr=False)
    encoding: ByteEncoding
    byte_length: int
    authenticated: Literal[True] = True
    warnings: list[str] = Field(default_factory=list)
