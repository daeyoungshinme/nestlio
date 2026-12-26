"""거래 외화 칸: transactions.foreign_currency·foreign_amount

nullable 칸 둘만 더한다(기존 행 변경 없음 — 롤백한 옛 코드는 칸을 모른 채 그대로 돈다).

Revision ID: d2a6e8c4f1b3
Revises: c4f8a2d6b9e1
Create Date: 2026-12-26 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d2a6e8c4f1b3"
down_revision: str | None = "c4f8a2d6b9e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.add_column(sa.Column("foreign_currency", sa.String(length=3), nullable=True))
        batch_op.add_column(sa.Column("foreign_amount", sa.Numeric(precision=14, scale=2), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.drop_column("foreign_amount")
        batch_op.drop_column("foreign_currency")
