"""SQLAlchemy 2.0 model for the workstation table.

Every business table in this project carries the shared audit columns:
id (UUID), org_id, site_id, created_at, created_by, updated_at, deleted_at.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, validates

from app.numbering import CODE_PATTERN, NumberFormatError, parse_code

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


WORKSTATION_STATUSES = ("available", "reserved", "leased", "disabled")


class Workstation(Base):
    """A single workstation inside a space unit.

    A workstation belongs to one space unit (an independent office or an open
    seating area). Its code is "floor F - unit - seq" and is validated in three
    layers: the API schema, this ORM validator and the DB CHECK constraint.
    """

    __tablename__ = "workstation"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    space_unit_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)

    code: Mapped[str] = mapped_column(String(16), nullable=False)
    floor_no: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_code: Mapped[str] = mapped_column(String(5), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="available")
    remark: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('available','reserved','leased','disabled')",
            name="workstation_status_enum",
        ),
        # Only live rows are unique per (site, code); a soft-deleted row frees
        # its code for a fresh workstation.
        Index(
            "uq_workstation_active_code",
            "site_id",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
    )

    @validates("code")
    def _validate_code(self, key: str, value: str) -> str:
        # Fail before the row reaches the database, whatever the caller did.
        try:
            parsed = parse_code(value)
        except NumberFormatError as exc:
            raise ValueError(str(exc)) from exc
        self.floor_no = parsed.floor_no
        self.unit_code = parsed.unit_code
        self.seq = parsed.seq
        return parsed.code

    @validates("status")
    def _validate_status(self, key: str, value: str) -> str:
        if value not in WORKSTATION_STATUSES:
            raise ValueError("status must be one of {}".format(", ".join(WORKSTATION_STATUSES)))
        return value

    def __repr__(self) -> str:
        return "<Workstation {} {}>".format(self.code, self.status)


#: PostgreSQL-only storage-layer guard. SQLite cannot run the POSIX '~' regex
#: operator, so the rule is attached only on PostgreSQL; on SQLite the ORM
#: validator and service layer enforce it. The Alembic migration adds the same
#: constraint for production deployments.
# PostgreSQL '~' is a *search* operator, so keep the anchors or a code such
# as '03F-A01-09' would match on its trailing '3F-A01-09' substring.
CODE_REGEX_BODY = CODE_PATTERN


@event.listens_for(Workstation.__table__, "after_create")
def _add_pg_regex_check(target, connection, **kw):
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            "ALTER TABLE workstation ADD CONSTRAINT ck_workstation_workstation_code_format "
            "CHECK (code ~ '" + CODE_REGEX_BODY + "')"
        )
