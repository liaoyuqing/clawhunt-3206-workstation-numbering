"""AC2: an 8-workstation independent office generates exactly 8 workstations."""
from __future__ import annotations

from sqlalchemy import func, select

from app.models import Workstation
from app.service import generate_workstations


def _codes_for_unit(session, space_unit_id):
    stmt = (
        select(Workstation.code)
        .where(Workstation.space_unit_id == space_unit_id, Workstation.deleted_at.is_(None))
        .order_by(Workstation.code)
    )
    return list(session.execute(stmt).scalars().all())


def test_batch_generates_eight(session, ids):
    result = generate_workstations(
        session, floor_no=3, unit_code="A01", count=8, **ids
    )
    assert result.requested == 8
    assert result.created == 8
    assert result.existed == 0
    expected = ["3F-A01-{:02d}".format(i) for i in range(1, 9)]
    assert result.codes == expected
    assert _codes_for_unit(session, ids["space_unit_id"]) == expected


def test_batch_total_row_count(session, ids):
    generate_workstations(session, floor_no=3, unit_code="A01", count=8, **ids)
    total = session.execute(
        select(func.count()).select_from(Workstation).where(Workstation.space_unit_id == ids["space_unit_id"])
    ).scalar_one()
    assert total == 8


def test_batch_invalid_unit_fails_without_rows(session, ids):
    from app.service import WorkstationError
    import pytest

    with pytest.raises(WorkstationError):
        generate_workstations(session, floor_no=3, unit_code="a1", count=8, **ids)
    assert _codes_for_unit(session, ids["space_unit_id"]) == []


def test_batch_count_bounds(session, ids):
    from app.service import WorkstationError
    import pytest

    with pytest.raises(WorkstationError):
        generate_workstations(session, floor_no=3, unit_code="A01", count=0, **ids)
    with pytest.raises(WorkstationError):
        generate_workstations(session, floor_no=3, unit_code="A01", count=100, **ids)
