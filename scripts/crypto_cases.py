"""Public Fernet spec / CAVS fixtures; generated keys are never printed."""

FERNET_KEY = "cw_0x689RpI-jtRR7oE8h_eQsKImvJapLeSbXpwF4e4="
FERNET_TOKEN = (
    "gAAAAAAdwJ6wAAECAwQFBgcICQoLDA0ODy021cpGVWKZ_eEwCGM4BLLF_5CV9dOPmrhuVUPg"
    "JobwOz7JcbmrR64jVmpU4IwqDA=="
)
AES_KEY = {"data": "11754cd72aec309bf52f7687212e8957", "encoding": "hex"}
EMPTY = {"data": "", "encoding": "hex"}
ENVELOPE = {
    "version": 1,
    "algorithm": "aes-gcm",
    "encoding": "base64url",
    "nonce": "PIGdmpvtCHYVAwtl",
    "ciphertext": "JQMnxnSq9Heu8mdXSM9pcQ==",
    "tag_bytes": 16,
    "aad_mode": "external",
}

CRYPTO_SAMPLES = {
    "generate_key": {"algorithm": "fernet"},
    "fernet_encrypt": {"key": FERNET_KEY, "value": {"data": "中文", "encoding": "utf-8"}},
    "fernet_decrypt": {"key": FERNET_KEY, "token": FERNET_TOKEN, "output_encoding": "utf-8"},
    # Successful calls replace this public fixture with a same-instance generated key.
    "aes_gcm_encrypt": {"key": AES_KEY, "value": EMPTY, "aad": EMPTY},
    "aes_gcm_decrypt": {
        "key": AES_KEY,
        "envelope": ENVELOPE,
        "aad": EMPTY,
        "output_encoding": "hex",
    },
}
CRYPTO_FAILURES = [
    ("generate_key", {"algorithm": "fernet", "bits": 128}, "INVALID_INPUT"),
    ("generate_key", {"algorithm": "aes-cbc"}, "INVALID_INPUT"),
    ("fernet_encrypt", {"key": "private-key-marker", "value": EMPTY}, "INVALID_INPUT"),
    (
        "fernet_decrypt",
        {**CRYPTO_SAMPLES["fernet_decrypt"], "ttl_seconds": 0},
        "AUTHENTICATION_FAILED",
    ),
    (
        "fernet_decrypt",
        {**CRYPTO_SAMPLES["fernet_decrypt"], "token": "AAAA"},
        "AUTHENTICATION_FAILED",
    ),
    ("aes_gcm_encrypt", CRYPTO_SAMPLES["aes_gcm_encrypt"], "UNSUPPORTED_INPUT"),
    (
        "aes_gcm_decrypt",
        {**CRYPTO_SAMPLES["aes_gcm_decrypt"], "aad": {"data": "01", "encoding": "hex"}},
        "AUTHENTICATION_FAILED",
    ),
    (
        "aes_gcm_decrypt",
        {**CRYPTO_SAMPLES["aes_gcm_decrypt"], "envelope": {**ENVELOPE, "nonce": "AAAA"}},
        "INVALID_INPUT",
    ),
    (
        "aes_gcm_decrypt",
        {**CRYPTO_SAMPLES["aes_gcm_decrypt"], "key": {"data": "00", "encoding": "hex"}},
        "INVALID_INPUT",
    ),
    (
        "aes_gcm_encrypt",
        {**CRYPTO_SAMPLES["aes_gcm_encrypt"], "nonce": "AAAAAAAAAAAAAAAA"},
        "INVALID_INPUT",
    ),
]


async def prepare_sample(call, name, sample):
    if name != "aes_gcm_encrypt":
        return sample
    result = await call("generate_key", {"request": {"algorithm": "aes-gcm", "bits": 128}})
    if result.isError:
        raise AssertionError("AES test key generation failed")
    return {**sample, "key": result.structuredContent["key"]}


async def exercise_crypto(call, tools):
    """Stateful successful flow and tamper calls over an independent client transport."""
    generated = await call("generate_key", {"request": {"algorithm": "aes-gcm"}})
    assert not generated.isError
    key = generated.structuredContent["key"]
    payload = {
        "key": key,
        "value": {"data": "private-crypto-marker", "encoding": "utf-8"},
        "aad": {"data": "private-aad-marker", "encoding": "utf-8"},
    }
    first = await call("aes_gcm_encrypt", {"request": payload})
    second = await call("aes_gcm_encrypt", {"request": payload})
    assert not first.isError and not second.isError
    assert (
        first.structuredContent["envelope"]["nonce"]
        != second.structuredContent["envelope"]["nonce"]
    )
    assert key["data"] not in first.model_dump_json()
    decrypt = {
        "key": key,
        "envelope": first.structuredContent["envelope"],
        "aad": payload["aad"],
        "output_encoding": "utf-8",
    }
    plain = await call("aes_gcm_decrypt", {"request": decrypt})
    assert not plain.isError and plain.structuredContent["data"] == "private-crypto-marker"
    failed = await call("aes_gcm_decrypt", {"request": {**decrypt, "aad": EMPTY}})
    assert failed.isError and "AUTHENTICATION_FAILED" in failed.content[0].text
    assert "private-" not in failed.model_dump_json()
    assert "structuredContent" not in failed.model_dump(exclude_none=True)
    for name in ("generate_key", "aes_gcm_encrypt"):
        assert tools[name].annotations.readOnlyHint is False
    for name in ("generate_key", "fernet_encrypt", "aes_gcm_encrypt", "fernet_decrypt"):
        assert tools[name].annotations.idempotentHint is False
    fernet = await call("generate_key", {"request": {"algorithm": "fernet"}})
    fernet_key = fernet.structuredContent["key"]["data"]
    encrypted = await call(
        "fernet_encrypt", {"request": {"key": fernet_key, "value": payload["value"]}}
    )
    assert not encrypted.isError and fernet_key not in encrypted.model_dump_json()
    decrypted = await call(
        "fernet_decrypt",
        {
            "request": {
                "key": fernet_key,
                "token": encrypted.structuredContent["token"],
                "ttl_seconds": 60,
                "output_encoding": "utf-8",
            }
        },
    )
    assert not decrypted.isError and decrypted.structuredContent["data"] == "private-crypto-marker"
    return [key["data"], fernet_key]


def crypto_cases(Case):
    return [
        Case(
            "Fernet公开向量",
            "fernet_decrypt",
            CRYPTO_SAMPLES["fernet_decrypt"],
            expected={"data": "hello", "authenticated": True},
        ),
        Case(
            "AES-GCM公开向量",
            "aes_gcm_decrypt",
            CRYPTO_SAMPLES["aes_gcm_decrypt"],
            expected={"data": "", "authenticated": True},
        ),
        Case(
            "密码输入限额",
            "fernet_encrypt",
            {"key": FERNET_KEY, "value": {"data": "x" * 131073, "encoding": "utf-8"}},
            "INPUT_LIMIT",
        ),
        Case(
            "Fernet TTL非法类型",
            "fernet_decrypt",
            {**CRYPTO_SAMPLES["fernet_decrypt"], "ttl_seconds": True},
            "INVALID_INPUT",
        ),
        Case(
            "Fernet未知当前时间",
            "fernet_decrypt",
            {**CRYPTO_SAMPLES["fernet_decrypt"], "current_time": 1},
            "INVALID_INPUT",
        ),
        Case(
            "AES禁止短标签",
            "aes_gcm_decrypt",
            {**CRYPTO_SAMPLES["aes_gcm_decrypt"], "envelope": {**ENVELOPE, "tag_bytes": 12}},
            "INVALID_INPUT",
        ),
    ]
