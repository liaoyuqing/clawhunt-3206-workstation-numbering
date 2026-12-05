"""create workstation table

Revision ID: 0001_workstation
Revises:
Create Date: 2026-11-07
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_workstation"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Same regex as app/numbering.py CODE_PATTERN. Anchors are required because
#: the PostgreSQL '~' operator searches rather than matches the whole string.
CODE_REGEX_BODY = r"^[1-9][0-9]?F-[A-Z]{1,3}[0-9]{2}-(0[1-9]|[1-9][0-9])$"


def upgrade() -> None:
    op.create_table(
        "workstation",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("space_unit_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("floor_no", sa.Integer(), nullable=False),
        sa.Column("unit_code", sa.String(length=5), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="available"),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("code ~ '" + CODE_REGEX_BODY + "'", name="workstation_code_format"),
        sa.CheckConstraint(
            "status IN ('available','reserved','leased','disabled')",
            name="workstation_status_enum",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workstation"),
    )
    op.create_index("ix_workstation_org_id", "workstation", ["org_id"])
    op.create_index("ix_workstation_site_id", "workstation", ["site_id"])
    op.create_index("ix_workstation_space_unit_id", "workstation", ["space_unit_id"])
    op.create_index("ix_workstation_deleted_at", "workstation", ["deleted_at"])
    op.create_index(
        "uq_workstation_active_code",
        "workstation",
        ["site_id", "code"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_workstation_active_code", table_name="workstation")
    op.drop_index("ix_workstation_deleted_at", table_name="workstation")
    op.drop_index("ix_workstation_space_unit_id", table_name="workstation")
    op.drop_index("ix_workstation_site_id", table_name="workstation")
    op.drop_index("ix_workstation_org_id", table_name="workstation")
    op.drop_table("workstation")
