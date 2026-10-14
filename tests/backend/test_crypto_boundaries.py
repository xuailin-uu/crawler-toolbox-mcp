import asyncio
import base64
import logging

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.codecs import ByteValue
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline


def value(data="", encoding="hex"):
    return {"data": data, "encoding": encoding}


def request(name, **payload):
    return INPUT_MODELS[name].model_validate(payload)


def test_cavs_nonempty_plaintext_and_aad_both_directions():
    # pyca/cryptography 50.0.2 vectors, AES/GCM/gcmEncryptExtIV128.rsp, Count=0:
    # Keylen=128, IVlen=96, PTlen=128, AADlen=128, Taglen=128 (CAVS 14.0).
    key = value("c939cc13397c1d37de6ae0e1cb7c423c")
    nonce = bytes.fromhex("b3d8cc017cbb89b39e0f67e2")
    raw = "c3b3c41f113a31b73d9a5cd432103069"
    aad = value("24825602bd12a984e0092d3e448eda5f")
    expected = "93fe7d9e9bfd10348a5606e5cafa7354" + "0032a1dc85f1c9786925a2e71d8272dd"
    cipher = process_offline(
        "aes_gcm_encrypt",
        request("aes_gcm_encrypt", key=key, value=value(raw), aad=aad),
        Limits(),
        nonce=nonce,
    )
    assert base64.urlsafe_b64decode(cipher.envelope.ciphertext).hex() == expected
    plain = process_offline(
        "aes_gcm_decrypt",
        request(
            "aes_gcm_decrypt",
            key=key,
            envelope=cipher.envelope.model_dump(),
            aad=aad,
            output_encoding="hex",
        ),
        Limits(),
    )
    assert plain.data == raw and plain.byte_length == 16
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        process_offline(
            "aes_gcm_encrypt",
            request(
                "aes_gcm_encrypt",
                key={"data": "password", "encoding": "hex"},
                value=value(),
                aad=value(),
            ),
            Limits(),
            nonce=nonce,
        )


def test_output_limit_burns_nonce_and_authentication_logs_are_safe(caplog):
    caplog.set_level(logging.INFO)

    async def exercise():
        runner = FormattingRunner(Limits(aes_max_calls=2, max_output_bytes=600))
        generated = await runner.run("generate_key", request("generate_key", algorithm="aes-gcm"))
        payload = request(
            "aes_gcm_encrypt",
            key=generated.key.model_dump(),
            value=value("private-crypto-marker" * 20, "utf-8"),
            aad=value("private-aad-marker", "utf-8"),
        )
        with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
            await runner.run("aes_gcm_encrypt", payload)
        small = payload.model_copy(update={"value": ByteValue(data="ff", encoding="hex")})
        cipher = await runner.run("aes_gcm_encrypt", small)
        assert base64.urlsafe_b64decode(cipher.envelope.nonce) == (1).to_bytes(12, "big")
        with pytest.raises(ToolboxError, match="AUTHENTICATION_FAILED"):
            await runner.run(
                "aes_gcm_decrypt",
                request(
                    "aes_gcm_decrypt",
                    key=generated.key.model_dump(),
                    envelope=cipher.envelope.model_dump(),
                    aad=value(),
                    output_encoding="hex",
                ),
            )
        assert generated.key.data not in caplog.text

    asyncio.run(exercise())
    assert "private-crypto-marker" not in caplog.text and "private-aad-marker" not in caplog.text
    assert "AUTHENTICATION_FAILED" in caplog.text


@pytest.mark.parametrize("version", [True, 1.0, "1"])
def test_envelope_version_requires_actual_integer(version):
    from scripts.crypto_cases import CRYPTO_SAMPLES, ENVELOPE

    with pytest.raises(ValidationError):
        request(
            "aes_gcm_decrypt",
            **{**CRYPTO_SAMPLES["aes_gcm_decrypt"], "envelope": {**ENVELOPE, "version": version}},
        )


def test_cancelled_aes_worker_is_reaped_and_nonce_is_not_reused(monkeypatch):
    import sys

    async def exercise():
        runner = FormattingRunner(Limits(aes_max_calls=1, max_concurrency=1))
        generated = await runner.run("generate_key", request("generate_key", algorithm="aes-gcm"))
        payload = request(
            "aes_gcm_encrypt", key=generated.key.model_dump(), value=value(), aad=value()
        )
        original = asyncio.create_subprocess_exec
        children = []

        async def slow(*args, **kwargs):
            child = await original(sys.executable, "-c", "import time; time.sleep(30)", **kwargs)
            children.append(child)
            return child

        monkeypatch.setattr(asyncio, "create_subprocess_exec", slow)
        task = asyncio.create_task(runner.run("aes_gcm_encrypt", payload))
        while not children:
            await asyncio.sleep(0.001)
        with pytest.raises(ToolboxError, match="BUSY"):
            await runner.run("aes_gcm_encrypt", payload)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert children[0].returncode is not None
        assert not runner.slots.locked()
        with pytest.raises(ToolboxError, match="RESOURCE_LIMIT"):
            await runner.run("aes_gcm_encrypt", payload)
        assert len(children) == 1

    asyncio.run(exercise())
