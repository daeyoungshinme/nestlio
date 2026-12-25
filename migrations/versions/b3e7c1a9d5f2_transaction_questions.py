"""거래 확인 요청(배우자에게 묻기): transaction_questions

새 테이블만 만든다(기존 행 변경 없음).

Revision ID: b3e7c1a9d5f2
Revises: d8b2f6a4c1e7
Create Date: 2026-12-25 15:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3e7c1a9d5f2"
down_revision: Union[str, None] = "d8b2f6a4c1e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "transaction_questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("asked_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body", sa.String(length=200), nullable=False),
        sa.Column("answer", sa.String(length=200), nullable=True),
        sa.Column("answered_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["transaction_id"], ["household.transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["asked_by_id"], ["household.users.id"]),
        sa.ForeignKeyConstraint(["answered_by_id"], ["household.users.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_transaction_questions_transaction_id"),
        "transaction_questions",
        ["transaction_id"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_household_transaction_questions_transaction_id"),
        table_name="transaction_questions",
        schema="household",
    )
    op.drop_table("transaction_questions", schema="household")
