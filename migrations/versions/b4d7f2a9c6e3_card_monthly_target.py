"""카드 혜택을 받으려면 한 달에 써야 하는 금액(실적): cards.monthly_target

nullable이라 기존 행은 비어 있고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: b4d7f2a9c6e3
Revises: a6e2c4d8b1f7
Create Date: 2026-12-14 11:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4d7f2a9c6e3"
down_revision: Union[str, None] = "a6e2c4d8b1f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("cards", sa.Column("monthly_target", sa.Numeric(12, 2), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("cards", "monthly_target", schema="household")
