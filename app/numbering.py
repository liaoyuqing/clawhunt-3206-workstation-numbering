"""Workstation numbering rule: <floor>F-<unit>-<two digit sequence>.

The rule is expressed once here and reused by three layers:
  * the Pydantic input schema (API layer, returns 422),
  * the SQLAlchemy model validator (ORM layer, raises before flush),
  * the PostgreSQL CHECK constraint (storage layer, rejects raw SQL).

Grammar (agreed for the member-space platform):
  floor  := [1-9][0-9]?F              floor 1..99, no leading zero, capital F
  unit   := [A-Z]{1,3}[0-9]{2}       1-3 capital letters + exactly two digits
  seq    := 01..99                   two digits; 00 is not a valid workstation
  code   := floor "-" unit "-" seq

Example: 3F-A01-07  (floor 3, space unit A01, workstation 7)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

#: Canonical regex; the same string is embedded in the PostgreSQL CHECK.
CODE_PATTERN = r"^[1-9][0-9]?F-[A-Z]{1,3}[0-9]{2}-(0[1-9]|[1-9][0-9])$"
CODE_REGEX = re.compile(CODE_PATTERN)
#: Same rule with capture groups, used to split a valid code into segments.
PARSE_REGEX = re.compile(r"^([1-9][0-9]?)F-([A-Z]{1,3}[0-9]{2})-(0[1-9]|[1-9][0-9])$")
UNIT_REGEX = re.compile(r"^[A-Z]{1,3}[0-9]{2}$")

MAX_SEQ = 99
MAX_FLOOR = 99


class NumberFormatError(ValueError):
    """Raised when a workstation code does not follow the numbering rule."""

    def __init__(self, code: object, reason: str) -> None:
        self.code = code
        self.reason = reason
        super().__init__("invalid workstation code {!r}: {}".format(code, reason))


@dataclass(frozen=True)
class WorkstationCode:
    """A parsed, structurally valid workstation code."""

    floor_code: str
    floor_no: int
    unit_code: str
    seq: int

    @property
    def code(self) -> str:
        return "{}-{}-{:02d}".format(self.floor_code, self.unit_code, self.seq)

    def __str__(self) -> str:
        return self.code


def _require_int(value: object, name: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise NumberFormatError(value, "{} must be an integer".format(name))
    if not low <= value <= high:
        raise NumberFormatError(value, "{} must be between {} and {}".format(name, low, high))
    return value


def parse_code(code: object) -> WorkstationCode:
    """Parse a code into its segments, or raise NumberFormatError."""
    if not isinstance(code, str):
        raise NumberFormatError(code, "code must be a string")
    if code == "":
        raise NumberFormatError(code, "code must not be empty")
    # Exact match only: surrounding or inner whitespace is a format error,
    # otherwise two different strings could share one visual identifier.
    if code != code.strip() or re.search(r"\s", code):
        raise NumberFormatError(code, "whitespace is not allowed")
    match = PARSE_REGEX.match(code)
    if match is None:
        raise NumberFormatError(
            code,
            "expected <floor>F-<unit>-<seq>, e.g. 3F-A01-07 "
            "(floor 1-99, unit 1-3 capital letters + 2 digits, seq 01-99)",
        )
    floor_code = match.group(1) + "F"
    unit_code = match.group(2)
    seq = int(match.group(3))
    return WorkstationCode(
        floor_code=floor_code,
        floor_no=int(floor_code[:-1]),
        unit_code=unit_code,
        seq=seq,
    )


def validate_code(code: object) -> str:
    """Return the code unchanged when valid, otherwise raise."""
    return parse_code(code).code


def build_code(floor_no: int, unit_code: str, seq: int) -> str:
    """Compose a code from its parts, validating every part."""
    _require_int(floor_no, "floor_no", 1, MAX_FLOOR)
    _require_int(seq, "seq", 1, MAX_SEQ)
    if not isinstance(unit_code, str) or UNIT_REGEX.match(unit_code) is None:
        raise NumberFormatError(unit_code, "unit_code must be 1-3 capital letters + 2 digits")
    return validate_code("{:d}F-{}-{:02d}".format(floor_no, unit_code, seq))


def is_valid(code: object) -> bool:
    try:
        parse_code(code)
    except NumberFormatError:
        return False
    return True


def code_prefix(floor_no: int, unit_code: str) -> str:
    """Return the shared prefix (e.g. '3F-A01-') for a floor and space unit."""
    _require_int(floor_no, "floor_no", 1, MAX_FLOOR)
    if not isinstance(unit_code, str) or UNIT_REGEX.match(unit_code) is None:
        raise NumberFormatError(unit_code, "unit_code must be 1-3 capital letters + 2 digits")
    return "{:d}F-{}-".format(floor_no, unit_code)


def validate_count(count: object, *, maximum: int = MAX_SEQ) -> int:
    return _require_int(count, "count", 1, maximum)
