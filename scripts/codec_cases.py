"""Public byte examples and RFC 4231 HMAC vector, no real credentials."""


def codec_cases(Case):
    value = {"data": "abc", "encoding": "utf-8"}
    key = {"data": "0b" * 20, "encoding": "hex"}
    hmac_value = {"data": "Hi There", "encoding": "utf-8"}
    signature = "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"
    cases = []
    for mode, expected in (("component", "a%20b%2Bc"), ("form", "a+b%2Bc")):
        cases.append(
            Case(
                f"URL编码/{mode}",
                "codec_encode",
                {
                    "value": {"data": "a b+c", "encoding": "utf-8"},
                    "format": "url",
                    "url_mode": mode,
                },
                expected={"data": expected, "byte_length": 5},
            )
        )
    cases.extend(
        [
            Case(
                "URL单次解码",
                "codec_decode",
                {
                    "data": "%252F+a",
                    "format": "url",
                    "url_mode": "component",
                    "output_encoding": "utf-8",
                },
                expected={"data": "%2F+a"},
            ),
            Case(
                "二进制输出",
                "codec_decode",
                {"data": "/w==", "format": "base64", "output_encoding": "hex"},
                expected={"data": "ff"},
            ),
            Case(
                "无padding",
                "codec_decode",
                {
                    "data": "Zg",
                    "format": "base64url",
                    "padding": "omitted",
                    "output_encoding": "utf-8",
                },
                expected={"data": "f"},
            ),
            Case(
                "UTF16BE字节",
                "codec_encode",
                {"value": {"data": "中文", "encoding": "utf-16-be"}, "format": "hex"},
                expected={"data": "4e2d6587"},
            ),
            Case(
                "SHA256公开向量",
                "hash_digest",
                {"value": value},
                expected={
                    "digest": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
                },
            ),
            Case(
                "SHA3标准向量",
                "hash_digest",
                {"value": value, "algorithm": "sha3_256"},
                expected={
                    "digest": "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"
                },
            ),
            Case(
                "MD5兼容",
                "hash_digest",
                {"value": value, "algorithm": "md5", "allow_legacy": True},
                expected={"digest": "900150983cd24fb0d6963f7d28e17f72"},
            ),
            Case(
                "RFC4231计算",
                "hmac_compute",
                {"value": hmac_value, "key": key},
                expected={"digest": signature},
            ),
            Case(
                "RFC4231校验",
                "hmac_verify",
                {"value": hmac_value, "key": key, "signature": signature},
                expected={"verified": True},
            ),
            Case(
                "HMAC篡改",
                "hmac_verify",
                {"value": value, "key": key, "signature": signature},
                expected={"verified": False},
            ),
            Case(
                "编码输入限额",
                "codec_encode",
                {"value": {"data": "x" * 131073, "encoding": "utf-8"}, "format": "hex"},
                "INPUT_LIMIT",
            ),
        ]
    )
    for fmt, data in (
        ("base64", "Zg"),
        ("base64", "Zg==\n"),
        ("base64url", "/w=="),
        ("hex", "f"),
        ("hex", "ff ff"),
    ):
        cases.append(
            Case(
                f"非法编码/{fmt}/{data!r}",
                "codec_decode",
                {"data": data, "format": fmt, "output_encoding": "hex"},
                "INVALID_INPUT",
            )
        )
    return cases
