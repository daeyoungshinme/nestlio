"""두 번 적은 내역 후보에서 넘긴 거래 쌍: duplicate_dismissals

새 테이블만 만든다(기존 행 변경 없음).

Revision ID: a6e2c4d8b1f7
Revises: f5d1b3c8a9e4
Create Date: 2026-12-13 19:40:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a6e2c4d8b1f7"
down_revision: Union[str, None] = "f5d1b3c8a9e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "duplicate_dismissals",
        sa.Column("first_id", sa.Integer(), nullable=False),
        sa.Column("second_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["first_id"], ["household.transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["second_id"], ["household.transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("first_id", "second_id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_duplicate_dismissals_second_id"),
        "duplicate_dismissals",
        ["second_id"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_household_duplicate_dismissals_second_id"), table_name="duplicate_dismissals", schema="household"
    )
    op.drop_table("duplicate_dismissals", schema="household")
