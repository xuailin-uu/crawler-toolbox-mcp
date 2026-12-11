from dataclasses import dataclass, field
from html.parser import HTMLParser

import jsbeautifier
from jsbeautifier.javascript.beautifier import Beautifier

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.formatting import FormatResult, IndentedInput, WarningItem

VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
BLOCK = frozenset(
    "html head body div section article header footer main nav aside ul ol li dl dt dd "
    "table thead tbody tfoot tr td th caption colgroup p h1 h2 h3 h4 h5 h6 form "
    "fieldset legend figure figcaption blockquote details summary hr meta link".split()
)
SENSITIVE = frozenset("pre textarea script style title code".split())


class FormattingOnlyBeautifier(Beautifier):
    def __init__(self, limits):
        super().__init__()
        self.limits = limits
        self.token_count = 0
        self.nesting = 0

    def unpack(self, source, evalcode=False):
        # eval_code=False still allows static unpackers in jsbeautifier 1.15.4.
        return source

    def handle_token(self, token):
        self.token_count += 1
        if self.token_count > self.limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "JavaScript token 超过上限。")
        if token.type in ("TK_START_BLOCK", "TK_START_EXPR"):
            self.nesting += 1
            if self.nesting > self.limits.max_depth:
                raise ToolboxError("DEPTH_LIMIT", "JavaScript 嵌套超过上限。")
        elif token.type in ("TK_END_BLOCK", "TK_END_EXPR"):
            self.nesting = max(0, self.nesting - 1)
        super().handle_token(token)


@dataclass
class Element:
    tag: str
    start: str
    end: str = ""
    children: list = field(default_factory=list)


class ConservativeHtmlParser(HTMLParser):
    """Keep original tokens; reject unbalanced tags instead of repairing caller HTML."""

    CDATA_CONTENT_ELEMENTS = ("script", "style", "textarea", "title")

    def __init__(self, text, limits):
        super().__init__(convert_charrefs=False)
        self.source = text
        self.limits = limits
        self.root = Element("", "")
        self.stack = [self.root]
        self.nodes = 0
        self.offsets = [0]
        for line in text.split("\n"):
            self.offsets.append(self.offsets[-1] + len(line) + 1)

    def append(self, item):
        self.nodes += 1
        if self.nodes > self.limits.max_nodes:
            raise ToolboxError("NODE_LIMIT", "HTML 节点超过上限。")
        self.stack[-1].children.append(item)

    def original_token(self, terminator):
        line, column = self.getpos()
        start = self.offsets[line - 1] + column
        end = self.source.find(terminator, start)
        if end < 0:
            raise ToolboxError("INVALID_INPUT", "HTML 标记未闭合。")
        return self.source[start : end + len(terminator)]

    def handle_starttag(self, tag, attrs):
        element = Element(tag, self.get_starttag_text())
        self.append(element)
        if tag not in VOID:
            self.stack.append(element)
            if len(self.stack) - 1 > self.limits.max_depth:
                raise ToolboxError("DEPTH_LIMIT", "HTML 嵌套超过上限。")

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            raise ToolboxError("UNSUPPORTED_INPUT", "HTML 自闭合语法仅支持 void 标签。")
        self.append(Element(tag, self.get_starttag_text()))

    def handle_endtag(self, tag):
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            raise ToolboxError("UNSUPPORTED_INPUT", "HTML 标签须显式配对；不自动修复或补齐。")
        self.stack.pop().end = self.original_token(">")

    def handle_data(self, data):
        if "<" in data and self.stack[-1].tag not in SENSITIVE:
            raise ToolboxError("UNSUPPORTED_INPUT", "文本中的小于号须转义；不修复残缺 HTML。")
        self.append(data)

    def handle_entityref(self, name):
        token = self.original_token(";")
        if token != f"&{name};":
            raise ToolboxError("UNSUPPORTED_INPUT", "HTML 实体须显式使用分号终止。")
        self.append(token)

    def handle_charref(self, name):
        token = self.original_token(";")
        if token != f"&#{name};":
            raise ToolboxError("UNSUPPORTED_INPUT", "HTML 字符引用须显式使用分号终止。")
        self.append(token)

    def handle_comment(self, data):
        self.append(self.original_token("-->"))

    def handle_decl(self, decl):
        if not decl.lower().startswith("doctype ") or "[" in decl:
            raise ToolboxError("UNSUPPORTED_INPUT", "仅支持普通 DOCTYPE 声明。")
        self.append(self.original_token(">"))

    def handle_pi(self, data):
        raise ToolboxError("UNSUPPORTED_INPUT", "不支持处理指令。")

    def unknown_decl(self, data):
        raise ToolboxError("UNSUPPORTED_INPUT", "不支持扩展声明。")


def _original(element):
    return (
        element.start
        + "".join(
            _original(child) if isinstance(child, Element) else child for child in element.children
        )
        + element.end
    )


def _html(element, indent, level=0):
    # A subtree containing text, inline tags, comments or sensitive elements stays byte-for-byte.
    if element.tag in SENSITIVE or element.tag and element.tag not in BLOCK:
        return _original(element)
    if any(
        isinstance(child, str)
        and child.strip()
        or isinstance(child, Element)
        and child.tag not in BLOCK
        for child in element.children
    ):
        return _original(element)
    children = [child for child in element.children if isinstance(child, Element)]
    if not children:
        return _original(element)
    child_level = level + bool(element.tag)
    body = "\n".join(
        " " * indent * child_level + _html(child, indent, child_level) for child in children
    )
    if not element.tag:
        return body
    return element.start + "\n" + body + "\n" + " " * indent * level + element.end


def format_html(request: IndentedInput, limits: Limits) -> FormatResult:
    parser = ConservativeHtmlParser(request.text, limits)
    parser.feed(request.text)
    parser.close()
    if len(parser.stack) != 1:
        raise ToolboxError("UNSUPPORTED_INPUT", "HTML 标签须显式闭合；不自动修复。")
    return FormatResult(
        format="html",
        text=_html(parser.root, request.indent),
        warnings=[
            WarningItem(
                code="CONSERVATIVE_HTML",
                message="混合文本及空白敏感子树保持原样；仅缩进纯块级结构。",
            ),
            WarningItem(
                code="HTML_WHITESPACE",
                message="结构空白可能影响 CSS 展示或 DOM 文本；输出须人工确认。",
            ),
        ],
    )


def format_javascript(request: IndentedInput, limits: Limits) -> FormatResult:
    options = jsbeautifier.default_options()
    options.indent_size = request.indent
    options.eval_code = False
    options.unescape_strings = False
    options.editorconfig = False
    options.eol = "\n"
    text = FormattingOnlyBeautifier(limits).beautify(request.text, options)
    return FormatResult(
        format="javascript",
        text=text,
        warnings=[
            WarningItem(
                code="FORMATTER_NOT_VALIDATOR",
                message="仅排版，不执行、解包或验证 JavaScript；格式化结果须复核。",
            )
        ],
    )
