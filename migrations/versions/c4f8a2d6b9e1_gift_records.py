"""경조사 장부: gift_records

새 테이블만 만든다(기존 행 변경 없음).

Revision ID: c4f8a2d6b9e1
Revises: b3e7c1a9d5f2
Create Date: 2026-12-25 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4f8a2d6b9e1"
down_revision: Union[str, None] = "b3e7c1a9d5f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gift_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("direction", sa.String(length=10), nullable=False),
        sa.Column("person_name", sa.String(length=50), nullable=False),
        sa.Column("relation", sa.String(length=30), nullable=True),
        sa.Column("event_kind", sa.String(length=20), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("side_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("memo", sa.String(length=200), nullable=True),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["side_user_id"], ["household.users.id"]),
        sa.ForeignKeyConstraint(["transaction_id"], ["household.transactions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_id"], ["household.users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transaction_id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_gift_records_person_name"),
        "gift_records",
        ["person_name"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_household_gift_records_person_name"), table_name="gift_records", schema="household")
    op.drop_table("gift_records", schema="household")
