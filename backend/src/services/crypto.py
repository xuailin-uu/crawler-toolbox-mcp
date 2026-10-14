"""Bounded authenticated encryption; no raw primitives, key storage or input execution."""

from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.src.core.errors import ToolboxError
from backend.src.schemas.crypto import (
    AesEnvelope,
    AesResult,
    FernetResult,
    KeyResult,
    PlaintextResult,
)
from backend.src.services.codecs import decode_bytes, encode_bytes, value_bytes


def authentication_failed():
    return ToolboxError("AUTHENTICATION_FAILED", "认证失败，未返回明文。")


def aes_key_bytes(key):
    raw = value_bytes(key)
    if len(raw) not in (16, 24, 32):
        raise ToolboxError("INVALID_INPUT", "AES 密钥必须为 128、192 或 256 位随机字节。")
    return raw


def fernet_instance(key):
    if len(decode_bytes(key, "base64url")) != 32:
        raise ToolboxError("INVALID_INPUT", "Fernet 密钥必须为 Base64URL 表示的 32 字节。")
    return Fernet(key.encode("ascii"))


def generate_key(request, limits):
    raw = (
        decode_bytes(Fernet.generate_key().decode("ascii"), "base64url")
        if request.algorithm == "fernet"
        else AESGCM.generate_key(bit_length=request.bits)
    )
    warnings = ["返回密钥会进入客户端及可能的模型上下文；请自行妥善保存，不要写入日志。"]
    if request.algorithm == "aes-gcm":
        warnings.append("此密钥仅供本实例加密；禁止在其他进程或协议中复用它进行加密。")
    return KeyResult(
        algorithm=request.algorithm,
        bits=request.bits,
        key={
            "data": encode_bytes(raw, request.output_encoding),
            "encoding": request.output_encoding,
        },
        encryption_max_calls=limits.aes_max_calls if request.algorithm == "aes-gcm" else None,
        encryption_ttl_seconds=limits.aes_key_ttl_seconds
        if request.algorithm == "aes-gcm"
        else None,
        warnings=warnings,
    )


def plaintext_result(raw, request, algorithm):
    return PlaintextResult(
        algorithm=algorithm,
        data=encode_bytes(raw, request.output_encoding),
        encoding=request.output_encoding,
        byte_length=len(raw),
    )


def fernet_encrypt(request, limits):
    cipher = fernet_instance(request.key)
    raw = value_bytes(request.value)
    return FernetResult(
        token=cipher.encrypt(raw).decode("ascii"),
        byte_length=len(raw),
        warnings=["Fernet token 的生成时间戳可见；此格式不等价于网站 AES-CBC 密文。"],
    )


def fernet_decrypt(request, limits):
    cipher = fernet_instance(request.key)
    # Representation errors are input errors; unauthentic tokens share one safe error.
    decode_bytes(request.token, "base64url")
    try:
        raw = cipher.decrypt(request.token.encode("ascii"), ttl=request.ttl_seconds)
    except InvalidToken:
        raise authentication_failed() from None
    return plaintext_result(raw, request, "fernet")


def aes_gcm_encrypt(request, limits, nonce=None):
    key = aes_key_bytes(request.key)
    if nonce is None or len(nonce) != 12:
        raise ToolboxError("UNSUPPORTED_INPUT", "AES 加密须使用服务分配的 nonce。")
    raw, aad = value_bytes(request.value), value_bytes(request.aad)
    ciphertext = AESGCM(key).encrypt(nonce, raw, aad)
    return AesResult(
        envelope=AesEnvelope(
            version=1,
            algorithm="aes-gcm",
            encoding="base64url",
            nonce=encode_bytes(nonce, "base64url"),
            ciphertext=encode_bytes(ciphertext, "base64url"),
            tag_bytes=16,
            aad_mode="external",
        ),
        byte_length=len(raw),
    )


def aes_gcm_decrypt(request, limits):
    key = aes_key_bytes(request.key)
    nonce = decode_bytes(request.envelope.nonce, "base64url")
    ciphertext = decode_bytes(request.envelope.ciphertext, "base64url")
    if len(nonce) != 12 or len(ciphertext) < 16:
        raise ToolboxError("INVALID_INPUT", "AES-GCM 需要 12 字节 nonce 和完整 16 字节标签。")
    try:
        raw = AESGCM(key).decrypt(nonce, ciphertext, value_bytes(request.aad))
    except InvalidTag:
        raise authentication_failed() from None
    return plaintext_result(raw, request, "aes-gcm")
