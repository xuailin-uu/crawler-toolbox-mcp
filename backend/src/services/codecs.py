"""Strict, single-pass byte representations; no inferred encodings or lossy fallback."""

import base64
import binascii
import re
from urllib.parse import quote_from_bytes, unquote_to_bytes

from backend.src.core.errors import ToolboxError
from backend.src.schemas.codecs import CodecResult

TEXT_ENCODINGS = {"utf-8", "latin-1", "utf-16-be", "utf-16-le"}


def invalid():
    return ToolboxError("INVALID_INPUT", "数据不符合指定编码或规范表示。")


def encode_bytes(raw, encoding, padding="required"):
    try:
        if encoding in TEXT_ENCODINGS:
            return raw.decode(encoding, errors="strict")
        if encoding == "hex":
            return raw.hex()
        encoder = base64.b64encode if encoding == "base64" else base64.urlsafe_b64encode
        text = encoder(raw).decode("ascii")
        return text if padding == "required" else text.rstrip("=")
    except UnicodeError:
        raise invalid() from None


def decode_bytes(text, encoding, padding="required"):
    try:
        if encoding in TEXT_ENCODINGS:
            return text.encode(encoding, errors="strict")
        if encoding == "hex":
            # bytes.fromhex silently accepts whitespace; this contract does not.
            if not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", text):
                raise invalid()
            return bytes.fromhex(text)
        alphabet = r"[A-Za-z0-9+/]*={0,2}" if encoding == "base64" else r"[A-Za-z0-9_-]*={0,2}"
        if not re.fullmatch(alphabet, text) or (padding == "omitted" and "=" in text):
            raise invalid()
        padded = text if padding == "required" else text + "=" * (-len(text) % 4)
        raw = base64.b64decode(
            padded, altchars=b"-_" if encoding == "base64url" else None, validate=True
        )
        # Reject excess padding and nonzero unused bits, too.
        if encode_bytes(raw, encoding, padding) != text:
            raise invalid()
        return raw
    except (UnicodeError, ValueError, binascii.Error):
        raise invalid() from None


def value_bytes(value):
    return decode_bytes(value.data, value.encoding)


def codec_encode(request, limits):
    raw = value_bytes(request.value)
    if request.format == "url":
        text = quote_from_bytes(raw, safe="")
        if request.url_mode == "form":
            text = text.replace("%20", "+")
    else:
        text = encode_bytes(raw, request.format, request.padding)
    return CodecResult(
        data=text,
        encoding=request.format,
        byte_length=len(raw),
        padding=request.padding if request.format in ("base64", "base64url") else None,
        url_mode=request.url_mode,
    )


def codec_decode(request, limits):
    if request.format == "url":
        text = request.data
        if not text.isascii() or re.search(r"%(?![0-9a-fA-F]{2})", text):
            raise invalid()
        if request.url_mode == "form":
            text = text.replace("+", " ")
        raw = unquote_to_bytes(text)
    else:
        raw = decode_bytes(request.data, request.format, request.padding)
    return CodecResult(
        data=encode_bytes(raw, request.output_encoding),
        encoding=request.output_encoding,
        byte_length=len(raw),
        padding="required" if request.output_encoding in ("base64", "base64url") else None,
        url_mode=request.url_mode,
    )
