"""계좌 잔액을 실제와 맞춘 시각: accounts.balance_checked_at

nullable이라 기존 행은 "확인한 적 없음"이고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: e3a7c5d9b1f4
Revises: d9b2e6f4a1c8
Create Date: 2026-12-16 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e3a7c5d9b1f4"
down_revision: Union[str, None] = "d9b2e6f4a1c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("balance_checked_at", sa.DateTime(), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("accounts", "balance_checked_at", schema="household")
