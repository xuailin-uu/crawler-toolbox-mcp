"""Static shell spelling adapter; never resolve variables, commands or external files."""

import html
import re

from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import WarningItem
from backend.src.services.request_common import reject


def warning(code, message):
    return WarningItem(code=code, message=message)


def prepare_text(request):
    text, notes = request.text, []
    if "\x00" in text:
        reject("不支持 NUL。")
    if request.decode_html_entities:
        decoded = html.unescape(text)
        if decoded != text:
            notes.append(
                warning("HTML_ENTITIES_DECODED", "已显式单次解码 HTML 实体，输入含义可能改变。")
            )
        text = decoded
    dialect = request.dialect
    if dialect == "auto":
        dialect = "cmd" if re.search(r"\^(?:\\)?\r?\n|\^\"", text) else "posix"
        if re.search(r"`\r?\n", text):
            dialect = "powershell"
    if dialect == "cmd":
        if re.search(r"%[A-Za-z_][A-Za-z_0-9]*%|![A-Za-z_][A-Za-z_0-9]*!", text):
            reject("不支持 CMD 环境变量展开。")
        text = re.sub(r"\^(?:\\)?\r?\n", "", text)
        # Browser CMD exports use ^" wrappers and ^\^" inside JSON strings.
        text = text.replace('^\\^"', '\\"').replace('^"', '"')
        notes.append(warning("SHELL_ADAPTED", "已按 CMD 抓包文本处理续行和 caret 引号。"))
    elif dialect == "powershell":
        text = re.sub(r"`\r?\n", "", text)
        notes.append(warning("SHELL_ADAPTED", "已按 PowerShell 处理续行和字面量引号。"))
    return text.strip(), dialect, notes


def tokenize(text, dialect, limits):
    tokens, word, quote, started, index = [], [], None, False, 0
    while index < len(text):
        char = text[index]
        if char == "$" and quote is None and dialect == "posix" and text[index : index + 2] == "$'":
            literal, index = ansi_literal(text, index + 2)
            word.append(literal)
            started = True
        elif (
            char == "'"
            and quote == "'"
            and dialect == "powershell"
            and text[index : index + 2] == "''"
        ):
            word.append("'")
            index += 2
            continue
        elif char in ("'", '"') and (quote is None or quote == char):
            quote = None if quote else char
            started = True
        elif char == "\\" and dialect == "posix" and quote != "'":
            index = escaped_character(text, index, word, quote)
            started = True
        elif (
            char == "\\" and dialect == "cmd" and quote == '"' and text[index : index + 2] == '\\"'
        ):
            word.append('"')
            index += 1
        elif char == "`" and dialect == "powershell" and quote != "'":
            index += 1
            if index >= len(text):
                reject("PowerShell 转义不完整。")
            word.append({"n": "\n", "r": "\r", "t": "\t"}.get(text[index], text[index]))
            started = True
        elif char in ("$", "`") and quote != "'" and dialect != "cmd":
            reject("不支持动态变量、命令替换或 PowerShell 表达式。")
        elif quote is None and char in ";&|<>()\n\r":
            reject("仅支持单条 cURL，不执行 shell 操作符或多行命令。")
        elif quote is None and char.isspace():
            if started:
                tokens.append("".join(word))
                word, started = [], False
        elif char == "^" and dialect == "cmd" and index + 1 < len(text):
            index += 1
            word.append(text[index])
            started = True
        else:
            word.append(char)
            started = True
        if len(tokens) > limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "cURL token 数量超过上限。")
        index += 1
    if quote:
        raise ToolboxError("INVALID_INPUT", "cURL 引号语法无效。")
    if started:
        tokens.append("".join(word))
    if len(tokens) > limits.max_nodes:
        raise ToolboxError("NODE_LIMIT", "cURL token 数量超过上限。")
    return tokens


def ansi_literal(text, index):
    output = bytearray()
    escapes = {"a": 7, "b": 8, "e": 27, "E": 27, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11}
    while index < len(text):
        char = text[index]
        if char == "'":
            try:
                value = output.decode("utf-8", errors="strict")
            except UnicodeError:
                reject("ANSI-C 字节必须可无损表示为 UTF-8。")
            if "\x00" in value:
                reject("不支持 NUL。")
            return value, index
        if char != "\\":
            output.extend(char.encode("utf-8"))
        else:
            index += 1
            if index >= len(text):
                break
            char = text[index]
            if char in escapes:
                output.append(escapes[char])
            elif char in "\\'\"":
                output.extend(char.encode("utf-8"))
            elif char in "xuU" or char in "01234567":
                width = {"x": 2, "u": 4, "U": 8}.get(char, 3)
                digits_start = index + 1 if char in "xuU" else index
                pattern = r"[0-9a-fA-F]" if char in "xuU" else r"[0-7]"
                match = re.match(pattern + "{1," + str(width) + "}", text[digits_start:])
                if not match:
                    reject("ANSI-C 数字转义无效。")
                code = int(match[0], 16 if char in "xuU" else 8)
                try:
                    output.extend(chr(code).encode("utf-8") if char in "uU" else bytes([code]))
                except (ValueError, UnicodeError):
                    reject("ANSI-C 转义超出有效字符范围。")
                index = digits_start + len(match[0]) - 1
            else:
                reject("未支持的 ANSI-C 转义。")
        index += 1
    raise ToolboxError("INVALID_INPUT", "ANSI-C 引号未闭合。")


def escaped_character(text, index, word, quote):
    if index + 1 >= len(text):
        raise ToolboxError("INVALID_INPUT", "cURL 转义不完整。")
    following = text[index + 1]
    if following == "\r" and text[index + 1 : index + 3] == "\r\n":
        return index + 2
    if following != "\n":
        if quote == '"' and following not in '\\"$`':
            word.append("\\")
        word.append(following)
    return index + 1
