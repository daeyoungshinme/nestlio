"""주말·공휴일 회차를 옮겨 적는 규칙: recurring_expenses.holiday_rule

"none"(그대로)·"next"(다음 평일)·"prev"(전 평일). server_default "none"이라 기존 행은 지금처럼 적힌다.

Revision ID: c3e8a5f1b7d9
Revises: a9c4e7b2d6f1
Create Date: 2026-12-23 09:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e8a5f1b7d9"
down_revision: Union[str, None] = "a9c4e7b2d6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recurring_expenses",
        sa.Column("holiday_rule", sa.String(length=4), server_default="none", nullable=False),
        schema="household",
    )


def downgrade() -> None:
    op.drop_column("recurring_expenses", "holiday_rule", schema="household")
