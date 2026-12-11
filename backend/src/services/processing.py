from backend.src.core.errors import ToolboxError
from backend.src.services import codecs, crypto, digests, regular, temporal
from backend.src.services.curl_request import parse_curl
from backend.src.services.formatting import format_offline
from backend.src.services.python_request import parse_requests
from backend.src.services.request_conversion import convert_request
from backend.src.utils.bounds import check_request, utf8_size

SERVICES = {
    "generate_key": crypto.generate_key,
    "fernet_encrypt": crypto.fernet_encrypt,
    "fernet_decrypt": crypto.fernet_decrypt,
    "aes_gcm_decrypt": crypto.aes_gcm_decrypt,
    "codec_encode": codecs.codec_encode,
    "codec_decode": codecs.codec_decode,
    "hash_digest": digests.hash_digest,
    "hmac_compute": digests.hmac_compute,
    "hmac_verify": digests.hmac_verify,
    "parse_curl": parse_curl,
    "parse_requests": parse_requests,
    "convert_request": convert_request,
    "time_now": temporal.time_now,
    "timestamp_to_datetime": temporal.timestamp_to_datetime,
    "datetime_to_timestamp": temporal.datetime_to_timestamp,
    "convert_timezone": temporal.convert_timezone,
    "time_difference": temporal.time_difference,
    "regex_templates": regular.regex_templates,
    "regex_match": regular.regex_match,
    "regex_replace": regular.regex_replace,
}


def process_offline(operation, request, limits, *, nonce=None):
    check_request(request, limits)
    service = crypto.aes_gcm_encrypt if operation == "aes_gcm_encrypt" else SERVICES.get(operation)
    if service is None:
        return format_offline(operation, request, limits)
    result = (
        service(request, limits, nonce=nonce)
        if operation == "aes_gcm_encrypt"
        else service(request, limits)
    )
    if utf8_size(result.model_dump_json()) > limits.max_output_bytes:
        raise ToolboxError("OUTPUT_LIMIT", "完整结构化结果超过输出字节上限。")
    return result
