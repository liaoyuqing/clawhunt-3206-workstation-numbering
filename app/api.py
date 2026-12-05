"""FastAPI router exposing create and batch-generate endpoints."""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Workstation
from app.schemas import BatchGenerateRequest, BatchGenerateResult, WorkstationCreate, WorkstationOut
from app.service import (
    DuplicateWorkstationError,
    WorkstationError,
    create_workstation,
    generate_workstations,
)

router = APIRouter(prefix="/api/v1/workstations", tags=["workstations"])


def get_session() -> Session:
    """Dependency replaced by the app factory with the live sessionmaker."""
    raise RuntimeError("session dependency not configured")


@router.post("", response_model=WorkstationOut, status_code=http_status.HTTP_201_CREATED)
def create_one(payload: WorkstationCreate, session: Session = Depends(get_session)) -> WorkstationOut:
    try:
        row = create_workstation(
            session,
            org_id=payload.org_id,
            site_id=payload.site_id,
            space_unit_id=payload.space_unit_id,
            code=payload.code,
            status=payload.status,
            remark=payload.remark,
            created_by=payload.created_by,
        )
    except DuplicateWorkstationError as exc:
        raise HTTPException(status_code=http_status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except WorkstationError as exc:
        raise HTTPException(status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return WorkstationOut.model_validate(row)


@router.post("/batch", response_model=BatchGenerateResult, status_code=http_status.HTTP_201_CREATED)
def batch_generate(
    payload: BatchGenerateRequest, session: Session = Depends(get_session)
) -> BatchGenerateResult:
    try:
        result = generate_workstations(
            session,
            org_id=payload.org_id,
            site_id=payload.site_id,
            space_unit_id=payload.space_unit_id,
            floor_no=payload.floor_no,
            unit_code=payload.unit_code,
            count=payload.count,
            status=payload.status,
            remark=payload.remark,
            created_by=payload.created_by,
        )
    except WorkstationError as exc:
        raise HTTPException(status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return BatchGenerateResult(
        requested=result.requested,
        created=result.created,
        existed=result.existed,
        codes=result.codes,
        created_codes=result.created_codes,
        existed_codes=result.existed_codes,
    )


@router.get("", response_model=List[WorkstationOut])
def list_workstations(
    site_id: Optional[uuid.UUID] = None,
    space_unit_id: Optional[uuid.UUID] = None,
    session: Session = Depends(get_session),
) -> List[WorkstationOut]:
    stmt = select(Workstation).where(Workstation.deleted_at.is_(None))
    if site_id is not None:
        stmt = stmt.where(Workstation.site_id == site_id)
    if space_unit_id is not None:
        stmt = stmt.where(Workstation.space_unit_id == space_unit_id)
    stmt = stmt.order_by(Workstation.code)
    return [WorkstationOut.model_validate(row) for row in session.execute(stmt).scalars().all()]
