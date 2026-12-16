"""되살릴 수 있게 남기는 마지막으로 건너뛴 회차: recurring_expenses.skipped_due_date

nullable이라 기존 행은 "건너뛴 회차 없음"이고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: f6b1d8a3c5e2
Revises: e3a7c5d9b1f4
Create Date: 2026-12-16 22:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f6b1d8a3c5e2"
down_revision: Union[str, None] = "e3a7c5d9b1f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("recurring_expenses", sa.Column("skipped_due_date", sa.Date(), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("recurring_expenses", "skipped_due_date", schema="household")
