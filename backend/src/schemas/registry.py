from backend.src.schemas.codecs import (
    CodecResult,
    DecodeInput,
    DigestInput,
    DigestResult,
    EncodeInput,
    HmacInput,
    HmacVerifyInput,
    VerifyResult,
)
from backend.src.schemas.formatting import (
    CookiesInput,
    FormatResult,
    HeadersInput,
    IndentedInput,
    JsonInput,
    TextInput,
    UrlInput,
)
from backend.src.schemas.regular import (
    RegexInput,
    RegexResult,
    ReplaceInput,
    TemplatesInput,
    TemplatesResult,
)
from backend.src.schemas.requests import ConvertRequestInput, ParseRequestInput, RequestResult
from backend.src.schemas.temporal import (
    DateTimestampInput,
    DifferenceInput,
    DifferenceResult,
    NowInput,
    TimeResult,
    TimestampInput,
    TimezoneInput,
)

INPUT_MODELS = {
    "codec_encode": EncodeInput,
    "codec_decode": DecodeInput,
    "hash_digest": DigestInput,
    "hmac_compute": HmacInput,
    "hmac_verify": HmacVerifyInput,
    "parse_curl": ParseRequestInput,
    "parse_requests": ParseRequestInput,
    "convert_request": ConvertRequestInput,
    "format_json": JsonInput,
    "format_python_dict": IndentedInput,
    "format_headers": HeadersInput,
    "format_cookies": CookiesInput,
    "format_url": UrlInput,
    "format_text": TextInput,
    "format_javascript": IndentedInput,
    "format_html": IndentedInput,
    "time_now": NowInput,
    "timestamp_to_datetime": TimestampInput,
    "datetime_to_timestamp": DateTimestampInput,
    "convert_timezone": TimezoneInput,
    "time_difference": DifferenceInput,
    "regex_templates": TemplatesInput,
    "regex_match": RegexInput,
    "regex_replace": ReplaceInput,
}

OUTPUT_MODELS = {name: FormatResult for name in INPUT_MODELS if name.startswith("format_")}
OUTPUT_MODELS.update(
    {
        "codec_encode": CodecResult,
        "codec_decode": CodecResult,
        "hash_digest": DigestResult,
        "hmac_compute": DigestResult,
        "hmac_verify": VerifyResult,
        "parse_curl": RequestResult,
        "parse_requests": RequestResult,
        "convert_request": RequestResult,
        "time_now": TimeResult,
        "timestamp_to_datetime": TimeResult,
        "datetime_to_timestamp": TimeResult,
        "convert_timezone": TimeResult,
        "time_difference": DifferenceResult,
        "regex_templates": TemplatesResult,
        "regex_match": RegexResult,
        "regex_replace": RegexResult,
    }
)
