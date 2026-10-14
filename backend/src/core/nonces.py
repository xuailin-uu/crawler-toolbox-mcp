"""Runner-owned AES usage ledger; never retain raw keys or evict counters."""

import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass

from backend.src.core.errors import ToolboxError
from backend.src.services.codecs import value_bytes
from backend.src.services.crypto import aes_key_bytes


@dataclass
class KeyUsage:
    created: float
    calls: int = 0


class NonceLedger:
    def __init__(self, limits):
        self.limits = limits
        self._secret = secrets.token_bytes(32)
        self._entries: dict[bytes, KeyUsage] = {}
        self._lock = threading.Lock()

    def _fingerprint(self, raw):
        return hmac.digest(self._secret, raw, hashlib.sha256)

    def register(self, key):
        fingerprint = self._fingerprint(aes_key_bytes(key))
        with self._lock:
            # A duplicate RNG result must never reset its existing counter.
            if fingerprint in self._entries:
                raise ToolboxError("RESOURCE_LIMIT", "随机密钥重复；请重新生成密钥。")
            if len(self._entries) >= self.limits.aes_max_keys:
                raise ToolboxError(
                    "RESOURCE_LIMIT", "本实例 AES 密钥登记已满；须重启并生成新密钥。"
                )
            self._entries[fingerprint] = KeyUsage(time.monotonic())

    def allocate(self, request):
        fingerprint = self._fingerprint(aes_key_bytes(request.key))
        # Validate representations before reserving; errors after reservation still consume it.
        value_bytes(request.value)
        value_bytes(request.aad)
        with self._lock:
            usage = self._entries.get(fingerprint)
            if usage is None:
                raise ToolboxError(
                    "UNSUPPORTED_INPUT", "加密密钥须由本运行实例 generate_key 生成。"
                )
            if time.monotonic() - usage.created >= self.limits.aes_key_ttl_seconds:
                raise ToolboxError("RESOURCE_LIMIT", "AES 加密密钥已过期；须生成新密钥。")
            if usage.calls >= self.limits.aes_max_calls:
                raise ToolboxError("RESOURCE_LIMIT", "AES 密钥加密次数已满；须生成新密钥。")
            nonce = usage.calls.to_bytes(12, "big")
            usage.calls += 1
            return nonce
