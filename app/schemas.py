"""Pydantic request and response schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.numbering import NumberFormatError, validate_code

Status = Literal["available", "reserved", "leased", "disabled"]


class WorkstationCreate(BaseModel):
    org_id: uuid.UUID
    site_id: uuid.UUID
    space_unit_id: uuid.UUID
    code: str = Field(..., max_length=16)
    status: Status = "available"
    remark: Optional[str] = None
    created_by: Optional[uuid.UUID] = None

    @field_validator("code")
    @classmethod
    def _code_format(cls, value: str) -> str:
        try:
            return validate_code(value)
        except NumberFormatError as exc:
            raise ValueError(str(exc)) from exc


class WorkstationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID
    space_unit_id: uuid.UUID
    code: str
    floor_no: int
    unit_code: str
    seq: int
    status: Status
    remark: Optional[str]
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime]


class BatchGenerateRequest(BaseModel):
    org_id: uuid.UUID
    site_id: uuid.UUID
    space_unit_id: uuid.UUID
    floor_no: int = Field(..., ge=1, le=99)
    unit_code: str = Field(..., min_length=3, max_length=5)
    count: int = Field(..., ge=1, le=99)
    status: Status = "available"
    remark: Optional[str] = None
    created_by: Optional[uuid.UUID] = None


class BatchGenerateResult(BaseModel):
    requested: int
    created: int
    existed: int
    codes: list[str]
    created_codes: list[str]
    existed_codes: list[str]
