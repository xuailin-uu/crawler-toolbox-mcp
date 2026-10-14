import asyncio
import logging

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.core.execution import FormattingRunner
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline


def run(name, limits=None, **request):
    return process_offline(name, INPUT_MODELS[name].model_validate(request), limits or Limits())


def value(data="abc", encoding="utf-8"):
    return {"data": data, "encoding": encoding}


@pytest.mark.parametrize(
    "format,text", [("base64", "5Lit5paH"), ("base64url", "5Lit5paH"), ("hex", "e4b8ade69687")]
)
def test_chinese_vectors(format, text):
    result = run("codec_encode", value=value("中文"), format=format)
    assert result.data == text and result.byte_length == 6
    assert run("codec_decode", data=text, format=format, output_encoding="utf-8").data == "中文"


@pytest.mark.parametrize(
    "encoding,hex_text",
    [("latin-1", "e9"), ("utf-8", "c3a9"), ("utf-16-be", "00e9"), ("utf-16-le", "e900")],
)
def test_character_encodings(encoding, hex_text):
    assert run("codec_encode", value=value("é", encoding), format="hex").data == hex_text
    assert run("codec_decode", data=hex_text, format="hex", output_encoding=encoding).data == "é"


@pytest.mark.parametrize(
    "mode,encoded,decoded",
    [("component", "a%20b%2Bc%2F", "a+b%2Fc"), ("form", "a+b%2Bc%2F", "a b%2Fc")],
)
def test_url_semantics_and_single_decode(mode, encoded, decoded):
    assert run("codec_encode", value=value("a b+c/"), format="url", url_mode=mode).data == encoded
    assert (
        run(
            "codec_decode", data="a+b%252Fc", format="url", url_mode=mode, output_encoding="utf-8"
        ).data
        == decoded
    )


@pytest.mark.parametrize("format", ["base64", "base64url", "hex"])
def test_empty_data(format):
    assert run("codec_encode", value=value(""), format=format).data == ""
    assert run("codec_decode", data="", format=format, output_encoding="hex").byte_length == 0


def test_padding_alphabet_and_arbitrary_bytes():
    assert (
        run("codec_encode", value=value("ff", "hex"), format="base64url", padding="omitted").data
        == "_w"
    )
    assert (
        run(
            "codec_decode", data="_w", format="base64url", padding="omitted", output_encoding="hex"
        ).data
        == "ff"
    )
    assert run("codec_decode", data="FF", format="hex", output_encoding="base64").data == "/w=="


@pytest.mark.parametrize(
    "format,data,padding",
    [
        ("base64", "Zg", "required"),
        ("base64", "Zh==", "required"),
        ("base64", "Zg===", "required"),
        ("base64", "Zg==\n", "required"),
        ("base64", "_w==", "required"),
        ("base64url", "/w==", "required"),
        ("base64url", "Zg==", "omitted"),
        ("base64url", "Z", "omitted"),
        ("hex", "ff ff", "required"),
        ("hex", "f", "required"),
    ],
)
def test_invalid_byte_representations(format, data, padding):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("codec_decode", data=data, format=format, padding=padding, output_encoding="hex")


@pytest.mark.parametrize("data", ["%", "%0G", "%F", "中文"])
def test_invalid_url(data):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("codec_decode", data=data, format="url", url_mode="component", output_encoding="utf-8")


@pytest.mark.parametrize(
    "payload",
    [
        {"value": value("中文", "latin-1"), "format": "hex"},
        {"value": value("\ud800"), "format": "hex"},
    ],
)
def test_invalid_text(payload):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("codec_encode", **payload)


@pytest.mark.parametrize(
    "data,encoding", [("ff", "utf-8"), ("00", "utf-16-le"), ("d800", "utf-16-be")]
)
def test_no_lossy_text_fallback(data, encoding):
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("codec_decode", data=data, format="hex", output_encoding=encoding)


@pytest.mark.parametrize(
    "options",
    [
        {"format": "url"},
        {"format": "hex", "url_mode": "form"},
        {"format": "hex", "padding": "omitted"},
        {"format": "hex", "unknown": True},
    ],
)
def test_reject_irrelevant_options(options):
    with pytest.raises(ValidationError):
        run("codec_encode", value=value(), **options)


@pytest.mark.parametrize(
    "algorithm,expected",
    [
        ("md5", "900150983cd24fb0d6963f7d28e17f72"),
        ("sha1", "a9993e364706816aba3e25717850c26c9cd0d89d"),
        ("sha224", "23097d223405d8228642a477bda255b32aadbce4bda0b3f7e36c9da7"),
        ("sha256", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
        (
            "sha384",
            "cb00753f45a35e8bb5a03d699ac65007272c32ab0eded1631a8b605a43ff5bed8086072ba1e7cc2358baeca134c825a7",
        ),
        (
            "sha512",
            "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
        ),
        ("sha3_224", "e642824c3f8cf24ad09234ee7d3c766fc9a3a5168d0c94ad73b46fdf"),
        ("sha3_256", "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"),
        (
            "sha3_384",
            "ec01498288516fc926459f58e2c6ad8df9b473cb0fc08c2596da7cf0e49be4b298d88cea927ac7f539f1edf228376d25",
        ),
        (
            "sha3_512",
            "b751850b1a57168a5693cd924b6b096e08f621827444f70d884f5d0240d2712e10e116e9192af3c91a7ec57647e3934057340b4cf408d5a56592f8274eec53f0",
        ),
        ("ripemd160", "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc"),
        ("sm3", "66c7f0f462eeedd9d1f2d46bdc10e4e24167c4875cf2f7a2297da02b8f4ba8e0"),
    ],
)
def test_public_abc_digest_vectors(algorithm, expected):
    result = run("hash_digest", value=value(), algorithm=algorithm, allow_legacy=True)
    assert result.digest == expected
    assert result.byte_length == len(expected) // 2


@pytest.mark.parametrize("algorithm", ["md5", "sha1", "ripemd160"])
def test_legacy_requires_opt_in(algorithm):
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT"):
        run("hash_digest", value=value(), algorithm=algorithm)
    assert run("hash_digest", value=value(), algorithm=algorithm, allow_legacy=True).warnings


RFC_SIGNATURE = "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"


def hmac_request():
    return {"value": value("Hi There"), "key": value("0b" * 20, "hex")}


def test_rfc4231_hmac_vector_and_tampering():
    assert run("hmac_compute", **hmac_request()).digest == RFC_SIGNATURE
    assert run("hmac_verify", **hmac_request(), signature=RFC_SIGNATURE.upper()).verified
    for change in ({"value": value("Hi There!")}, {"key": value("0c" * 20, "hex")}):
        assert not run(
            "hmac_verify", **{**hmac_request(), **change}, signature=RFC_SIGNATURE
        ).verified
    assert not run("hmac_verify", **hmac_request(), signature="00" * 32).verified
    assert not run("hmac_verify", **hmac_request(), signature="").verified


@pytest.mark.parametrize(
    "algorithm,expected",
    [
        ("sha224", "896fb1128abbdf196832107cd49df33f47b4b1169912ba4f53684b22"),
        (
            "sha384",
            "afd03944d84895626b0825f4ab46907f15f9dadbe4101ec682aa034c7cebc59cfaea9ea9076ede7f4af152e8b2fa9cb6",
        ),
        (
            "sha512",
            "87aa7cdea5ef619d4ff0b4241a1d6cb02379f4e2ce4ec2787ad0b30545e17cde"
            "daa833b7d6b8a702038b274eaea3f4e4be9d914eeb61f1702e696c203a126854",
        ),
    ],
)
def test_rfc4231_other_sha2(algorithm, expected):
    assert run("hmac_compute", **hmac_request(), algorithm=algorithm).digest == expected


@pytest.mark.parametrize("output_format", ["base64", "base64url"])
def test_hmac_output_and_verification_formats(output_format):
    result = run("hmac_compute", **hmac_request(), output_format=output_format)
    assert run(
        "hmac_verify", **hmac_request(), output_format=output_format, signature=result.digest
    ).verified


def test_empty_key_and_bad_signature_are_errors():
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("hmac_compute", value=value(), key=value(""))
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        run("hmac_verify", **hmac_request(), signature="zz")


@pytest.mark.parametrize(
    "algorithm",
    [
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
    ],
)
def test_hmac_all_algorithms_and_wrong_key(algorithm):
    options = {"algorithm": algorithm, "allow_legacy": True}
    computed = run("hmac_compute", **hmac_request(), **options)
    assert run("hmac_verify", **hmac_request(), **options, signature=computed.digest).verified
    assert not run(
        "hmac_verify",
        **{**hmac_request(), "key": value("another public test key")},
        **options,
        signature=computed.digest,
    ).verified


@pytest.mark.parametrize(
    "algorithm,expected",
    [
        ("md5", "9294727a3638bb1c13f48ef8158bfc9d"),
        ("sha1", "b617318655057264e28bc0b6fb378c8ef146be00"),
    ],
)
def test_rfc2202_legacy_hmac_vectors(algorithm, expected):
    key_size = 16 if algorithm == "md5" else 20
    assert (
        run(
            "hmac_compute",
            value=value("Hi There"),
            key=value("0b" * key_size, "hex"),
            algorithm=algorithm,
            allow_legacy=True,
        ).digest
        == expected
    )


def test_unavailable_algorithm(monkeypatch):
    def unavailable(*args):
        raise ValueError("private-provider-marker")

    monkeypatch.setattr("backend.src.services.digests.hashlib.new", unavailable)
    with pytest.raises(ToolboxError, match="UNSUPPORTED_INPUT") as error:
        run("hash_digest", value=value(), algorithm="sm3")
    assert "private-provider-marker" not in str(error.value)


def test_combined_input_and_output_limits():
    with pytest.raises(ToolboxError, match="INPUT_LIMIT"):
        run("hmac_compute", Limits(max_input_bytes=100), value=value("x" * 50), key=value("y" * 50))
    with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
        run("codec_encode", Limits(max_output_bytes=100), value=value("x" * 100), format="hex")


def test_worker_hmac_logs_and_errors_are_safe(caplog):
    caplog.set_level(logging.INFO)
    runner = FormattingRunner(Limits())
    request = INPUT_MODELS["hmac_compute"].model_validate(
        {"value": value("private-codec-marker"), "key": value("private-key-marker")}
    )
    result = asyncio.run(runner.run("hmac_compute", request))
    assert "private-key-marker" not in result.model_dump_json()
    assert "private-key-marker" not in caplog.text and "private-codec-marker" not in caplog.text
    invalid = INPUT_MODELS["hmac_verify"].model_validate(
        {**request.model_dump(), "signature": "private-signature-marker"}
    )
    with pytest.raises(ToolboxError, match="INVALID_INPUT") as error:
        asyncio.run(runner.run("hmac_verify", invalid))
    assert "private-signature-marker" not in str(error.value) + caplog.text
