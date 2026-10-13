import re

import pytest
from pydantic import ValidationError

from backend.src.core.config import Limits
from backend.src.core.errors import ToolboxError
from backend.src.schemas.registry import INPUT_MODELS
from backend.src.services.processing import process_offline
from backend.src.services.regex_templates import TEMPLATES


def call(name="regex_match", limits=None, **kwargs):
    return process_offline(name, INPUT_MODELS[name](**kwargs), limits or Limits())


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda item: item.id)
def test_all_ten_templates_have_working_examples(template):
    result = call(template=template.id, text=template.example, mode="fullmatch")
    assert result.matched and result.count == 1
    assert result.matches[0].text == template.example


def test_template_discovery_contains_exactly_ten_distinct_patterns():
    result = call("regex_templates")
    assert len(result.templates) == len({item.id for item in result.templates}) == 10
    assert all(item.scope and item.recommended_mode == "fullmatch" for item in result.templates)


@pytest.mark.parametrize(
    "pattern,text,mode",
    [
        (r"(\d+)", "中文 a12 b34", "finditer"),
        (r"(?P<word>\w+)(?:=(\d+))?", "中文 x=42", "finditer"),
        (r"", "a", "finditer"),
        (r"x*", "abxd", "finditer"),
        (r"(?=a)", "aaa", "finditer"),
        (r"a+", "baaa", "search"),
        (r"a+", "baaa", "fullmatch"),
        (r"a+", "aaa", "fullmatch"),
        (r"abc", "", "search"),
    ],
)
def test_supported_subset_matches_python_re(pattern, text, mode):
    result = call(pattern=pattern, text=text, mode=mode)
    if mode == "finditer":
        expected = list(re.finditer(pattern, text))
    else:
        match = getattr(re, mode)(pattern, text)
        expected = [] if match is None else [match]
    assert result.matched == bool(expected)
    assert [(m.text, m.start, m.end, m.groups, m.named_groups) for m in result.matches] == [
        (m[0], m.start(), m.end(), list(m.groups()), m.groupdict()) for m in expected
    ]


def test_repeat_and_duplicate_named_captures_are_preserved():
    result = call(pattern=r"(?P<a>[ab])+", text="aba")
    assert result.matches[0].groups == ["a"]
    assert result.matches[0].captures == [["a", "b", "a"]]
    result = call(pattern=r"(?P<a>a)(?P<a>b)", text="ab")
    assert result.matches[0].named_groups == {"a": "b"}
    assert result.matches[0].captures == [["a", "b"]]


@pytest.mark.parametrize(
    "flags,pattern,text,count",
    [
        (["ignorecase"], "abc", "ABC", 1),
        (["multiline"], "^a$", "a\nb", 1),
        (["dotall"], "a.b", "a\nb", 1),
        (["verbose"], "a # comment\n b", "ab", 1),
        (["ascii"], r"\w+", "中文", 0),
    ],
)
def test_allowed_flags(flags, pattern, text, count):
    assert call(flags=flags, pattern=pattern, text=text).count == count


def test_engine_specific_difference_is_explicit():
    # regex supports variable-length lookbehind; re rejects it. VERSION0 is not a re sandbox.
    assert call(pattern=r"(?<=a+)b", text="aaab").count == 1
    with pytest.raises(re.error):
        re.compile(r"(?<=a+)b")


@pytest.mark.parametrize("pattern", ["[", "(?P<x>", "(?V1)a", "(?r)a", "(?L)a", r"(?=ab\K)"])
def test_invalid_or_disallowed_patterns_are_safe(pattern):
    with pytest.raises(ToolboxError, match="INVALID_INPUT|UNSUPPORTED_INPUT") as seen:
        call(pattern=pattern, text="private-regex-marker ab")
    assert "private-regex-marker" not in str(seen.value)


def test_engine_really_times_out_catastrophic_pattern():
    with pytest.raises(ToolboxError, match="TIMEOUT"):
        call(pattern=r"(a+)+$", text="a" * 10000 + "!", timeout_seconds=0.005)


def test_matches_limit_refuses_partial_result_and_exact_limit_works():
    assert call(pattern="a", text="aa", max_matches=2).count == 2
    with pytest.raises(ToolboxError, match="ITEM_LIMIT"):
        call(pattern="a", text="aaa", max_matches=2)
    with pytest.raises(ToolboxError, match="ITEM_LIMIT"):
        call(pattern="a", text="a", max_matches=3, limits=Limits(max_items=2))
    with pytest.raises(ToolboxError, match="ITEM_LIMIT"):
        call("regex_templates", limits=Limits(max_items=9))


def test_capture_node_output_and_input_limits():
    with pytest.raises(ToolboxError, match="NODE_LIMIT"):
        call(pattern=r"(a)+", text="aaaa", limits=Limits(max_nodes=3))
    with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
        call(pattern="a", text="a", limits=Limits(max_output_bytes=10))
    with pytest.raises(ToolboxError, match="INPUT_LIMIT"):
        call(pattern="a" * 30, text="a" * 30, limits=Limits(max_input_bytes=50))
    with pytest.raises(ValidationError):
        call(pattern="\ud800", text="a")
    with pytest.raises(ToolboxError, match="INVALID_INPUT"):
        call(pattern="a", text="a", timeout_seconds=1)


@pytest.mark.parametrize("pattern,text", [("x*", "abxd"), ("", "中文"), ("a+", "aba")])
def test_literal_replacement_matches_re_literal_semantics(pattern, text):
    result = call("regex_replace", pattern=pattern, text=text, replacement=r"\1")
    assert result.replaced_text == re.sub(pattern, lambda _: r"\1", text)


def test_literal_replacement_no_match_and_output_limit():
    assert call("regex_replace", pattern="z", text="a", replacement="x").replaced_text == "a"
    with pytest.raises(ToolboxError, match="OUTPUT_LIMIT"):
        call(
            "regex_replace",
            pattern="a",
            text="a" * 10,
            replacement="x" * 100,
            limits=Limits(max_output_bytes=900),
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"text": "x"},
        {"text": "x", "pattern": "x", "template": "integer"},
        {"text": "x", "template": "unknown"},
        {"text": "x", "pattern": "x", "mode": "match"},
        {"text": "x", "pattern": "x", "flags": ["locale"]},
        {"text": "x", "pattern": "x", "flags": ["ascii", "ascii"]},
        {"text": "x", "pattern": "x", "max_matches": 0},
        {"text": "x", "pattern": "x", "timeout_seconds": float("nan")},
    ],
)
def test_bad_regex_options(kwargs):
    with pytest.raises(ValidationError):
        INPUT_MODELS["regex_match"](**kwargs)
