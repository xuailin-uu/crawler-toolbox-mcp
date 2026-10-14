import hashlib
import hmac

from backend.src.core.errors import ToolboxError
from backend.src.schemas.codecs import DigestResult, VerifyResult
from backend.src.services.codecs import decode_bytes, encode_bytes, value_bytes

LEGACY = {"md5", "sha1", "ripemd160"}


def digest_policy(request):
    if request.algorithm in LEGACY and not request.allow_legacy:
        raise ToolboxError("UNSUPPORTED_INPUT", "此算法仅兼容用途，须显式启用 allow_legacy。")
    try:
        hashlib.new(request.algorithm)
    except ValueError:
        raise ToolboxError("UNSUPPORTED_INPUT", "当前部署环境不支持所选摘要算法。") from None
    return ["此算法仅用于既有协议兼容。"] if request.algorithm in LEGACY else []


def hash_digest(request, limits):
    warnings = digest_policy(request)
    raw = hashlib.new(request.algorithm, value_bytes(request.value)).digest()
    return digest_result(request, raw, warnings)


def hmac_bytes(request):
    key = value_bytes(request.key)
    if not key:
        raise ToolboxError("INVALID_INPUT", "HMAC 密钥不能为空。")
    try:
        return hmac.digest(key, value_bytes(request.value), request.algorithm)
    except ValueError:
        raise ToolboxError("UNSUPPORTED_INPUT", "当前部署环境不支持所选 HMAC 算法。") from None


def digest_result(request, raw, warnings):
    return DigestResult(
        algorithm=request.algorithm,
        output_format=request.output_format,
        digest=encode_bytes(raw, request.output_format),
        byte_length=len(raw),
        warnings=warnings,
    )


def hmac_compute(request, limits):
    warnings = digest_policy(request)
    return digest_result(request, hmac_bytes(request), warnings)


def hmac_verify(request, limits):
    warnings = digest_policy(request)
    expected = decode_bytes(request.signature, request.output_format)
    actual = hmac_bytes(request)
    return VerifyResult(
        algorithm=request.algorithm,
        verified=hmac.compare_digest(actual, expected),
        warnings=warnings,
    )
