"""Public offline samples with independent contract expectations."""

from dataclasses import dataclass, field

from scripts.codec_cases import codec_cases
from scripts.crypto_cases import crypto_cases
from scripts.formatting_cases import formatting_cases
from scripts.mcp_smoke import FAILURES, SAMPLES
from scripts.regex_cases import regex_cases
from scripts.request_cases import request_cases
from scripts.time_cases import time_cases


@dataclass(frozen=True)
class Case:
    name: str
    tool: str
    request: dict
    error: str | None = None
    expected: dict = field(default_factory=dict)
    contains: tuple[str, ...] = ()
    arguments: dict | None = None

    @property
    def group(self):
        if self.tool in (
            "generate_key",
            "fernet_encrypt",
            "fernet_decrypt",
            "aes_gcm_encrypt",
            "aes_gcm_decrypt",
        ):
            return "crypto"
        if self.tool in (
            "codec_encode",
            "codec_decode",
            "hash_digest",
            "hmac_compute",
            "hmac_verify",
        ):
            return "codecs"
        if self.tool in ("parse_curl", "parse_requests", "convert_request"):
            return "requests"
        if self.tool.startswith("format_"):
            return "formatting"
        return "regex" if self.tool.startswith("regex_") else "time"


def build_cases():
    cases = [Case(f"基础样例/{name}", name, sample) for name, sample in SAMPLES.items()]
    cases += [
        Case(f"基础错误/{index}/{name}", name, sample, code)
        for index, (name, sample, code) in enumerate(FAILURES, 1)
    ]
    for name, sample in SAMPLES.items():
        cases.extend(
            [
                Case(f"参数/未知字段/{name}", name, {**sample, "unknown": True}, "INVALID_INPUT"),
                Case(f"参数/缺少request/{name}", name, {}, "INVALID_INPUT", arguments={}),
                Case(
                    f"参数/多余顶层字段/{name}",
                    name,
                    sample,
                    "INVALID_INPUT",
                    arguments={"request": sample, "extra": True},
                ),
                Case(
                    f"参数/request类型/{name}",
                    name,
                    {},
                    "INVALID_INPUT",
                    arguments={"request": "invalid"},
                ),
            ]
        )
    cases.extend(formatting_cases(Case))
    cases.extend(time_cases(Case))
    cases.extend(regex_cases(Case))
    cases.extend(codec_cases(Case))
    cases.extend(crypto_cases(Case))
    cases.extend(request_cases(Case))
    return cases
