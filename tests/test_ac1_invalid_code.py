"""AC1: saving a workstation with a code that breaks the rule must fail.

Three layers are checked:
  * the ORM validator rejects a direct Workstation(...) with a bad code;
  * service.create_workstation raises WorkstationError before any row exists;
  * nothing is persisted (row count stays 0).
"""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import Workstation
from app.service import WorkstationError, create_workstation

BAD_CODES = [
    "3f-a01-07",     # lowercase
    "3FA01-07",      # separators missing
    "3F-A01-7",      # sequence not two digits
    "3F-A01-00",     # sequence zero
    "03F-A01-07",    # leading zero floor
    "3F-A1-07",      # unit number not two digits
    "3F-A01-07 ",    # trailing space
    "XYZ",           # unrelated string
]


def _count(session):
    return session.execute(select(func.count()).select_from(Workstation)).scalar_one()


@pytest.mark.parametrize("bad_code", BAD_CODES)
def test_service_rejects_bad_code(session, ids, bad_code):
    before = _count(session)
    with pytest.raises(WorkstationError):
        create_workstation(session, code=bad_code, **ids)
    assert _count(session) == before, "no row may be written for an invalid code"


@pytest.mark.parametrize("bad_code", BAD_CODES)
def test_orm_validator_rejects_bad_code(ids, bad_code):
    # Assigning the code attribute runs @validates immediately and raises,
    # so a bad object cannot even be constructed for the session.
    with pytest.raises(ValueError):
        Workstation(code=bad_code, **ids)


def test_valid_code_persists(session, ids):
    row = create_workstation(session, code="3F-A01-07", **ids)
    assert row.code == "3F-A01-07"
    assert row.floor_no == 3 and row.unit_code == "A01" and row.seq == 7
    assert _count(session) == 1
