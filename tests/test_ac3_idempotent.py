"""AC3: generating twice must not create duplicate workstations."""
from __future__ import annotations

import threading

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.models import Workstation
from app.service import generate_workstations


def _live_codes(session, space_unit_id):
    stmt = (
        select(Workstation.code)
        .where(Workstation.space_unit_id == space_unit_id, Workstation.deleted_at.is_(None))
        .order_by(Workstation.code)
    )
    return list(session.execute(stmt).scalars().all())


def test_second_run_creates_nothing(session, ids):
    first = generate_workstations(session, floor_no=3, unit_code="A01", count=8, **ids)
    second = generate_workstations(session, floor_no=3, unit_code="A01", count=8, **ids)
    assert first.created == 8
    assert second.created == 0
    assert second.existed == 8
    assert second.created_codes == []
    assert _live_codes(session, ids["space_unit_id"]) == [
        "3F-A01-{:02d}".format(i) for i in range(1, 9)
    ]


def test_partial_pre_existing_only_fills_gap(session, ids):
    # Pre-create workstations 1..3 manually, then ask for 1..8.
    generate_workstations(session, floor_no=3, unit_code="A01", count=3, **ids)
    result = generate_workstations(session, floor_no=3, unit_code="A01", count=8, **ids)
    assert result.created == 5
    assert result.existed == 3
    assert result.existed_codes == ["3F-A01-01", "3F-A01-02", "3F-A01-03"]
    assert result.created_codes == ["3F-A01-{:02d}".format(i) for i in range(4, 9)]
    assert len(_live_codes(session, ids["space_unit_id"])) == 8


def test_unique_index_blocks_duplicate_row(session, ids):
    from sqlalchemy.exc import IntegrityError

    generate_workstations(session, floor_no=3, unit_code="A01", count=1, **ids)
    # Bypass the service de-dup and try to insert a second live row directly.
    dup = Workstation(
        org_id=ids["org_id"],
        site_id=ids["site_id"],
        space_unit_id=ids["space_unit_id"],
        code="3F-A01-01",
    )
    session.add(dup)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_soft_deleted_code_can_be_reused(session, ids):
    from datetime import datetime

    first = generate_workstations(session, floor_no=3, unit_code="A01", count=1, **ids)
    row = session.execute(
        select(Workstation).where(Workstation.space_unit_id == ids["space_unit_id"])
    ).scalars().first()
    row.deleted_at = datetime.utcnow()
    session.flush()
    # After soft delete the same code is free again, so generation re-creates it.
    again = generate_workstations(session, floor_no=3, unit_code="A01", count=1, **ids)
    assert again.created == 1


def test_concurrent_generation_does_not_duplicate(engine, ids):
    """Two threads race to generate the same 8 workstations."""
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    barrier = threading.Barrier(2)
    results = {}
    errors = {}

    def worker(tag):
        sess = factory()
        try:
            barrier.wait(timeout=10)
            results[tag] = generate_workstations(sess, floor_no=5, unit_code="B02", count=8, **ids)
        except Exception as exc:  # pragma: no cover - only on real races
            errors[tag] = exc
            sess.rollback()
        finally:
            sess.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    check = factory()
    try:
        codes = [
            c
            for c in check.execute(
                select(Workstation.code).where(Workstation.space_unit_id == ids["space_unit_id"])
            ).scalars().all()
        ]
    finally:
        check.close()

    # Exactly 8 distinct live codes, no duplicates regardless of who won.
    assert len(codes) == len(set(codes))
    assert len(codes) == 8
