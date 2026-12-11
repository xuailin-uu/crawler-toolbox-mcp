from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatInput, FormatResult
from backend.src.services import http_fields, markup, structured, url_text
from backend.src.utils.bounds import check_input, utf8_size

SERVICES = {
    "format_json": structured.format_json,
    "format_python_dict": structured.format_python_dict,
    "format_headers": http_fields.format_headers,
    "format_cookies": http_fields.format_cookies,
    "format_url": url_text.format_url,
    "format_text": url_text.format_text,
    "format_javascript": markup.format_javascript,
    "format_html": markup.format_html,
}


def format_offline(operation: str, request: FormatInput, limits: Limits) -> FormatResult:
    check_input(request.text, limits)
    service = SERVICES.get(operation)
    if service is None:
        raise ToolboxError("UNSUPPORTED_INPUT", "未知格式化操作。")
    result = service(request, limits)
    result.input_bytes = utf8_size(request.text)
    # Bound the complete structured result, including rows/warnings, not only the rendered text.
    result.output_bytes = utf8_size(result.text)
    if utf8_size(result.model_dump_json()) > limits.max_output_bytes:
        raise ToolboxError("OUTPUT_LIMIT", "完整结构化结果超过输出字节上限。")
    return result
