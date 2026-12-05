"""Workstation services: validated create and idempotent batch generate."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import WORKSTATION_STATUSES, Workstation
from app.numbering import (
    MAX_SEQ,
    NumberFormatError,
    build_code,
    code_prefix,
    validate_code,
)


class WorkstationError(ValueError):
    """Base class for service-level validation failures."""


class DuplicateWorkstationError(WorkstationError):
    """Raised when a live workstation with the same code already exists."""


@dataclass
class BatchResult:
    requested: int
    created: int
    existed: int
    codes: List[str] = field(default_factory=list)
    created_codes: List[str] = field(default_factory=list)
    existed_codes: List[str] = field(default_factory=list)


def _as_uuid(value, name: str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError) as exc:
        raise WorkstationError(name + " must be a UUID") from exc


def _normalise_ids(org_id, site_id, space_unit_id) -> Tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    return (
        _as_uuid(org_id, "org_id"),
        _as_uuid(site_id, "site_id"),
        _as_uuid(space_unit_id, "space_unit_id"),
    )


def _check_status(status: str) -> str:
    if status not in WORKSTATION_STATUSES:
        raise WorkstationError("status must be one of " + ", ".join(WORKSTATION_STATUSES))
    return status


def _existing_codes(session: Session, site_id: uuid.UUID, codes: Sequence[str]) -> set:
    if not codes:
        return set()
    stmt = select(Workstation.code).where(
        Workstation.site_id == site_id,
        Workstation.deleted_at.is_(None),
        Workstation.code.in_(list(codes)),
    )
    return set(session.execute(stmt).scalars().all())


def create_workstation(
    session: Session,
    *,
    org_id,
    site_id,
    space_unit_id,
    code: str,
    status: str = "available",
    remark: Optional[str] = None,
    created_by: Optional[uuid.UUID] = None,
    commit: bool = True,
) -> Workstation:
    """Create one workstation.

    The code is validated here first (a bad format raises before anything
    touches the database), then a duplicate check runs against live rows, then
    the row is inserted. The DB unique index and CHECK are the final guard for
    concurrent writers.
    """
    try:
        normalized = validate_code(code)
    except NumberFormatError as exc:
        raise WorkstationError(str(exc)) from exc
    _check_status(status)
    org_uuid, site_uuid, unit_uuid = _normalise_ids(org_id, site_id, space_unit_id)

    if _existing_codes(session, site_uuid, [normalized]):
        raise DuplicateWorkstationError(
            "workstation " + normalized + " already exists on this site"
        )

    row = Workstation(
        org_id=org_uuid,
        site_id=site_uuid,
        space_unit_id=unit_uuid,
        code=normalized,
        status=status,
        remark=remark,
        created_by=created_by,
    )
    session.add(row)
    try:
        if commit:
            session.commit()
        else:
            session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise DuplicateWorkstationError(
            "workstation " + normalized + " collides with an existing row"
        ) from exc
    return row


def generate_workstations(
    session: Session,
    *,
    org_id,
    site_id,
    space_unit_id,
    floor_no: int,
    unit_code: str,
    count: int,
    status: str = "available",
    remark: Optional[str] = None,
    created_by: Optional[uuid.UUID] = None,
    commit: bool = True,
) -> BatchResult:
    """Idempotently generate count workstations for one space unit.

    Calling this twice for the same floor and unit creates only the missing
    codes, so the live total stays at count.
    """
    org_uuid, site_uuid, unit_uuid = _normalise_ids(org_id, site_id, space_unit_id)
    _check_status(status)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MAX_SEQ:
        raise WorkstationError("count must be an integer between 1 and " + str(MAX_SEQ))
    if isinstance(floor_no, bool) or not isinstance(floor_no, int) or not 1 <= floor_no <= 99:
        raise WorkstationError("floor_no must be an integer between 1 and 99")

    # Validate the prefix eagerly so a malformed unit fails before any build.
    try:
        prefix = code_prefix(floor_no, unit_code)
    except NumberFormatError as exc:
        raise WorkstationError(str(exc)) from exc
    wanted = [prefix + "{:02d}".format(seq) for seq in range(1, count + 1)]
    for code in wanted:
        build_code(floor_no, unit_code, int(code[-2:]))

    existing = _existing_codes(session, site_uuid, wanted)
    to_create = [code for code in wanted if code not in existing]

    rows = []
    for code in to_create:
        rows.append(
            Workstation(
                org_id=org_uuid,
                site_id=site_uuid,
                space_unit_id=unit_uuid,
                code=code,
                status=status,
                remark=remark,
                created_by=created_by,
            )
        )

    if rows:
        session.add_all(rows)
        try:
            if commit:
                session.commit()
            else:
                session.flush()
        except IntegrityError as exc:
            session.rollback()
            # A concurrent writer beat us to part of the range: re-read the
            # live state and report it instead of duplicating rows.
            existing_after = _existing_codes(session, site_uuid, wanted)
            created_after = [c for c in wanted if c not in existing_after]
            if not created_after:
                return BatchResult(
                    requested=count,
                    created=0,
                    existed=count,
                    codes=list(wanted),
                    created_codes=[],
                    existed_codes=list(wanted),
                )
            raise WorkstationError("concurrent generation collided: " + str(exc)) from exc

    existed_codes = [code for code in wanted if code in existing]
    return BatchResult(
        requested=count,
        created=len(to_create),
        existed=len(existed_codes),
        codes=list(wanted),
        created_codes=list(to_create),
        existed_codes=existed_codes,
    )


def soft_delete_workstation(session: Session, workstation: Workstation, when=None) -> None:
    workstation.deleted_at = when or datetime.utcnow()
    session.flush()
