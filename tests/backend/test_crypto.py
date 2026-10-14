import asyncio
import base64
import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits, load_limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.core.nonces import NonceLedger
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.codecs import value_bytes
from backend.src.services.processing import process_offline

# Official Fernet spec and NIST CAVS 14.0 GCM vectors; public fixture keys only.
FERNET_KEY = "cw_0x689RpI-jtRR7oE8h_eQsKImvJapLeSbXpwF4e4="
FERNET_TOKEN = (
    "gAAAAAAdwJ6wAAECAwQFBgcICQoLDA0ODy021cpGVWKZ_eEwCGM4BLLF_5CV9dOPmrhuVUPg"
    "JobwOz7JcbmrR64jVmpU4IwqDA=="
)
CAVS_KEY = "11754cd72aec309bf52f7687212e8957"
CAVS_NONCE = "3c819d9a9bed087615030b65"
CAVS_TAG = "250327c674aaf477aef2675748cf6971"


def value(data="", encoding="hex"):
    return {"data": data, "encoding": encoding}


def request(name, **payload):
    return INPUT_MODELS[name].model_validate(payload)


def run(name, limits=None, nonce=None, **payload):
    return process_offline(name, request(name, **payload), limits or Limits(), nonce=nonce)


def envelope(nonce=CAVS_NONCE, ciphertext=CAVS_TAG):
    return {
        "version": 1,
        "algorithm": "aes-gcm",
        "encoding": "base64url",
        "nonce": base64.urlsafe_b64encode(bytes.fromhex(nonce)).decode(),
        "ciphertext": base64.urlsafe_b64encode(bytes.fromhex(ciphertext)).decode(),
        "tag_bytes": 16,
        "aad_mode": "external",
    }


def test_fernet_official_vector_both_directions(monkeypatch):
    assert (
        run("fernet_decrypt", key=FERNET_KEY, token=FERNET_TOKEN, output_encoding="utf-8").data
        == "hello"
    )
    monkeypatch.setattr("cryptography.fernet.time.time", lambda: 499162800)
    monkeypatch.setattr("cryptography.fernet.os.urandom", lambda n: bytes(range(n)))
    assert (
        run("fernet_encrypt", key=FERNET_KEY, value=value("hello", "utf-8")).token == FERNET_TOKEN
    )


def test_fernet_ttl_clock_and_future(monkeypatch):
    monkeypatch.setattr("cryptography.fernet.time.time", lambda: 499162801)
    assert (
        run(
            "fernet_decrypt",
            key=FERNET_KEY,
            token=FERNET_TOKEN,
            output_encoding="utf-8",
            ttl_seconds=1,
        ).data
        == "hello"
    )
    for now in (499162802, 499162739):
        monkeypatch.setattr("cryptography.fernet.time.time", lambda now=now: now)
        with pytest.raises(ToolboxError, match="AUTHENTICATION_FAILED"):
            run(
                "fernet_decrypt",
                key=FERNET_KEY,
                token=FERNET_TOKEN,
                output_encoding="hex",
                ttl_seconds=1,
            )
    assert run(
        "fernet_decrypt", key=FERNET_KEY, token=FERNET_TOKEN, output_encoding="hex"
    ).authenticated


@pytest.mark.parametrize("change", ["key", "token", "version", "truncated"])
def test_fernet_authentication_has_one_safe_error(change):
    options = {"key": FERNET_KEY, "token": FERNET_TOKEN, "output_encoding": "utf-8"}
    if change == "key":
        options["key"] = base64.urlsafe_b64encode(b"x" * 32).decode()
    else:
        raw = bytearray(base64.urlsafe_b64decode(FERNET_TOKEN))
        if change == "truncated":
            raw = raw[:12]
        else:
            raw[0 if change == "version" else -1] ^= 1
        options["token"] = base64.urlsafe_b64encode(raw).decode()
    with pytest.raises(ToolboxError) as error:
        run("fernet_decrypt", **options)
    assert str(error.value) == "AUTHENTICATION_FAILED: 认证失败，未返回明文。"
    assert not hasattr(error.value, "data")


def test_cavs_gcm_external_vector_both_directions():
    cipher = run(
        "aes_gcm_encrypt",
        key=value(CAVS_KEY),
        value=value(),
        aad=value(),
        nonce=bytes.fromhex(CAVS_NONCE),
    )
    assert cipher.envelope.model_dump() == envelope()
    plain = run(
        "aes_gcm_decrypt",
        key=value(CAVS_KEY),
        envelope=envelope(),
        aad=value(),
        output_encoding="hex",
    )
    assert plain.data == "" and plain.authenticated


@pytest.mark.parametrize("change", ["key", "aad", "nonce", "tag", "ciphertext"])
def test_aes_authentication_has_one_safe_error(change):
    options = {
        "key": value(CAVS_KEY),
        "envelope": envelope(),
        "aad": value(),
        "output_encoding": "hex",
    }
    if change == "key":
        options["key"] = value("ff" * 16)
    elif change == "aad":
        options["aad"] = value("01")
    elif change == "nonce":
        options["envelope"] = envelope(nonce="00" * 12)
    elif change == "tag":
        options["envelope"] = envelope(ciphertext="00" * 16)
    else:
        options["envelope"] = envelope(ciphertext="01" + CAVS_TAG)
    with pytest.raises(ToolboxError) as error:
        run("aes_gcm_decrypt", **options)
    assert str(error.value) == "AUTHENTICATION_FAILED: 认证失败，未返回明文。"


@pytest.mark.parametrize("bits", [128, 192, 256])
@pytest.mark.parametrize("encoding", ["hex", "base64", "base64url"])
def test_generated_aes_lengths_and_randomness(bits, encoding):
    a = run("generate_key", algorithm="aes-gcm", bits=bits, output_encoding=encoding)
    b = run("generate_key", algorithm="aes-gcm", bits=bits, output_encoding=encoding)
    assert len(value_bytes(a.key)) == bits // 8 and a.key != b.key
    assert a.encryption_max_calls == 1048576 and a.encryption_ttl_seconds == 86400
    assert a.warnings and a.key.data not in repr(a)


def test_generated_fernet_key_and_binary_output():
    generated = run("generate_key", algorithm="fernet")
    assert generated.bits == 256 and generated.encryption_max_calls is None
    encrypted = run("fernet_encrypt", key=generated.key.data, value=value("ff00"))
    assert (
        run(
            "fernet_decrypt", key=generated.key.data, token=encrypted.token, output_encoding="hex"
        ).data
        == "ff00"
    )
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run(
            "fernet_decrypt", key=generated.key.data, token=encrypted.token, output_encoding="utf-8"
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"algorithm": "aes-cbc"},
        {"algorithm": "aes-gcm", "bits": 129},
        {"algorithm": "fernet", "bits": 128},
        {"algorithm": "fernet", "output_encoding": "hex"},
        {"algorithm": "fernet", "bits": True},
        {"algorithm": "fernet", "path": "/tmp/key"},
    ],
)
def test_invalid_generation_schema(payload):
    with pytest.raises(ValidationError):
        request("generate_key", **payload)


@pytest.mark.parametrize(
    "field,changed",
    [
        ("version", 2),
        ("algorithm", "aes-cbc"),
        ("encoding", "hex"),
        ("tag_bytes", 12),
        ("aad_mode", "embedded"),
        ("unknown", "private-crypto-marker"),
    ],
)
def test_invalid_envelope_schema(field, changed):
    with pytest.raises(ValidationError):
        request(
            "aes_gcm_decrypt",
            key=value(CAVS_KEY),
            envelope={**envelope(), field: changed},
            aad=value(),
            output_encoding="hex",
        )


@pytest.mark.parametrize("key", ["", "00", "00" * 15, "00" * 17, "00" * 31, "00" * 33, "ff ff"])
def test_invalid_aes_keys(key):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run(
            "aes_gcm_decrypt",
            key=value(key),
            envelope=envelope(),
            aad=value(),
            output_encoding="hex",
        )


@pytest.mark.parametrize("key", ["", "Zg==", FERNET_KEY.rstrip("="), FERNET_KEY + "\n"])
def test_invalid_fernet_keys(key):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("fernet_encrypt", key=key, value=value())


@pytest.mark.parametrize(
    "field,changed",
    [("nonce", ""), ("nonce", "AAAA"), ("ciphertext", ""), ("ciphertext", "private-crypto-marker")],
)
def test_invalid_aes_byte_layout(field, changed):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run(
            "aes_gcm_decrypt",
            key=value(CAVS_KEY),
            envelope={**envelope(), field: changed},
            aad=value(),
            output_encoding="hex",
        )


def test_limits_cover_keys_aad_plaintext_and_result():
    for name, payload in [
        ("fernet_encrypt", {"key": FERNET_KEY, "value": value("a" * 300, "utf-8")}),
        (
            "aes_gcm_decrypt",
            {
                "key": value(CAVS_KEY),
                "envelope": envelope(),
                "aad": value("a" * 300, "utf-8"),
                "output_encoding": "hex",
            },
        ),
    ]:
        with pytest.raises(ToolboxError, match="INPUT_LIMIT"):
            run(name, limits=Limits(max_input_bytes=200), **payload)
    for name, payload in [
        ("generate_key", {"algorithm": "fernet"}),
        ("fernet_encrypt", {"key": FERNET_KEY, "value": value()}),
        ("fernet_decrypt", {"key": FERNET_KEY, "token": FERNET_TOKEN, "output_encoding": "hex"}),
    ]:
        with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
            run(name, limits=Limits(max_output_bytes=10), **payload)


def test_ledger_atomic_no_reset_no_eviction_and_no_raw_keys():
    ledger = NonceLedger(Limits(aes_max_keys=1, aes_max_calls=100))
    key = run("generate_key", algorithm="aes-gcm").key
    ledger.register(key)
    payload = request("aes_gcm_encrypt", key=key.model_dump(), value=value(), aad=value())
    with ThreadPoolExecutor(max_workers=8) as pool:
        nonces = list(pool.map(lambda _: ledger.allocate(payload), range(100)))
    assert len(set(nonces)) == 100 and set(nonces) == {n.to_bytes(12, "big") for n in range(100)}
    with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
        ledger.allocate(payload)
    with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
        ledger.register(key)
    with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
        ledger.register(run("generate_key", algorithm="aes-gcm").key)
    assert value_bytes(key) not in ledger._entries
    assert key.data not in repr(ledger.__dict__)


def test_ledger_expiry_and_foreign_instance(monkeypatch):
    clock = [1.0]
    monkeypatch.setattr("backend.src.core.nonces.time.monotonic", lambda: clock[0])
    ledger = NonceLedger(Limits(aes_key_ttl_seconds=1))
    key = run("generate_key", algorithm="aes-gcm").key
    ledger.register(key)
    payload = request("aes_gcm_encrypt", key=key.model_dump(), value=value(), aad=value())
    assert ledger.allocate(payload) == bytes(12)
    clock[0] = 2.0
    with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
        ledger.allocate(payload)
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        NonceLedger(Limits()).allocate(payload)


def test_worker_encryption_multiple_nonces_and_restart_decryption(caplog):
    caplog.set_level(logging.INFO)

    async def exercise():
        runner = FormattingRunner(Limits(aes_max_calls=2))
        generated = await runner.run("generate_key", request("generate_key", algorithm="aes-gcm"))
        payload = request(
            "aes_gcm_encrypt",
            key=generated.key.model_dump(),
            value=value("private-crypto-marker", "utf-8"),
            aad=value("private-aad-marker", "utf-8"),
        )
        first, second = await asyncio.gather(
            runner.run("aes_gcm_encrypt", payload), runner.run("aes_gcm_encrypt", payload)
        )
        assert first.envelope.nonce != second.envelope.nonce
        with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
            await runner.run("aes_gcm_encrypt", payload)
        fresh = FormattingRunner(Limits())
        with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
            await fresh.run("aes_gcm_encrypt", payload)
        plaintext = await fresh.run(
            "aes_gcm_decrypt",
            request(
                "aes_gcm_decrypt",
                key=generated.key.model_dump(),
                envelope=first.envelope.model_dump(),
                aad=payload.aad.model_dump(),
                output_encoding="utf-8",
            ),
        )
        assert plaintext.data == "private-crypto-marker"
        assert generated.key.data not in first.model_dump_json()
        assert generated.key.data not in caplog.text

    asyncio.run(exercise())
    assert "private-crypto-marker" not in caplog.text and "private-aad-marker" not in caplog.text


def test_failed_worker_consumes_nonce(monkeypatch):
    async def exercise():
        runner = FormattingRunner(Limits(aes_max_calls=1, timeout_seconds=0.01))
        key = run("generate_key", algorithm="aes-gcm").key
        runner.nonces.register(key)
        payload = request("aes_gcm_encrypt", key=key.model_dump(), value=value(), aad=value())
        original = asyncio.create_subprocess_exec
        children = []

        async def slow(*args, **kwargs):
            import sys

            child = await original(sys.executable, "-c", "import time; time.sleep(30)", **kwargs)
            children.append(child)
            return child

        monkeypatch.setattr(asyncio, "create_subprocess_exec", slow)
        with pytest.raises(ToolboxError, match="TIMEOUT"):
            await runner.run("aes_gcm_encrypt", payload)
        assert children[0].returncode is not None
        with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
            await runner.run("aes_gcm_encrypt", payload)
        assert len(children) == 1

    asyncio.run(exercise())


@pytest.mark.parametrize("name", ["AES_MAX_KEYS", "AES_MAX_CALLS", "AES_KEY_TTL_SECONDS"])
def test_invalid_usage_configuration(monkeypatch, name):
    monkeypatch.setenv("TOOLBOX_" + name, "0")
    with pytest.raises(ValueError, match="Invalid TOOLBOX"):
        load_limits()
