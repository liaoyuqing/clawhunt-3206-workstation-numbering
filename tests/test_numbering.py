"""Unit tests for the numbering rule itself."""
from __future__ import annotations

import pytest

from app.numbering import (
    NumberFormatError,
    build_code,
    code_prefix,
    is_valid,
    parse_code,
    validate_code,
)


@pytest.mark.parametrize("code", ["3F-A01-01", "3F-A01-07", "12F-AB12-99", "1F-A00-01", "99F-ZZZ99-50"])
def test_valid_codes(code):
    assert validate_code(code) == code
    assert is_valid(code) is True


@pytest.mark.parametrize(
    "code,reason",
    [
        ("", "empty"),
        ("3f-a01-07", "lowercase floor letter / unit"),
        ("3FA01-07", "missing separators"),
        ("3F-A01-7", "one digit sequence"),
        ("3F-A01-00", "sequence zero"),
        ("03F-A01-07", "leading zero floor"),
        ("100F-A01-07", "floor over 99"),
        ("3F-A1-07", "one digit unit number"),
        ("3F-ABCD1-07", "four letters unit"),
        ("3F-A01-100", "three digit sequence"),
        ("3F-A01-07 ", "trailing space"),
        (" 3F-A01-07", "leading space"),
        ("3F A01 07", "spaces instead of dashes"),
        ("3F-A01", "missing sequence"),
        ("3F-A01-07-EXTRA", "trailing segment"),
    ],
)
def test_invalid_codes(code, reason):
    with pytest.raises(NumberFormatError):
        validate_code(code)
    assert is_valid(code) is False, reason


def test_parse_segments():
    parsed = parse_code("12F-AB12-99")
    assert parsed.floor_no == 12
    assert parsed.unit_code == "AB12"
    assert parsed.seq == 99
    assert parsed.code == "12F-AB12-99"


def test_non_string_rejected():
    for bad in (None, 307, ["3F-A01-07"], True):
        with pytest.raises(NumberFormatError):
            validate_code(bad)


def test_build_code_roundtrip():
    assert build_code(3, "A01", 7) == "3F-A01-07"
    with pytest.raises(NumberFormatError):
        build_code(0, "A01", 1)
    with pytest.raises(NumberFormatError):
        build_code(3, "a01", 1)
    with pytest.raises(NumberFormatError):
        build_code(3, "A01", 0)
    with pytest.raises(NumberFormatError):
        build_code(3, "A01", 100)


def test_code_prefix():
    assert code_prefix(3, "A01") == "3F-A01-"
    with pytest.raises(NumberFormatError):
        code_prefix(3, "A1")
