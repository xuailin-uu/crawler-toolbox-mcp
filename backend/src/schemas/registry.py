from backend.src.schemas.formatting import (
    CookiesInput,
    HeadersInput,
    IndentedInput,
    JsonInput,
    TextInput,
    UrlInput,
)

INPUT_MODELS = {
    "format_json": JsonInput,
    "format_python_dict": IndentedInput,
    "format_headers": HeadersInput,
    "format_cookies": CookiesInput,
    "format_url": UrlInput,
    "format_text": TextInput,
    "format_javascript": IndentedInput,
    "format_html": IndentedInput,
}
