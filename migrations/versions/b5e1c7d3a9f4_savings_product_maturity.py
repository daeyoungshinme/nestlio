"""예적금 만기: savings_products에 가입일·만기일·이율·예금/적금 구분

네 칸 모두 nullable — 기존 행은 그대로 두고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: b5e1c7d3a9f4
Revises: a8d4e2c6f1b3
Create Date: 2026-12-12 20:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5e1c7d3a9f4"
down_revision: Union[str, None] = "a8d4e2c6f1b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("savings_products", sa.Column("opened_on", sa.Date(), nullable=True), schema="household")
    op.add_column("savings_products", sa.Column("maturity_date", sa.Date(), nullable=True), schema="household")
    op.add_column("savings_products", sa.Column("interest_rate", sa.Numeric(5, 2), nullable=True), schema="household")
    op.add_column("savings_products", sa.Column("deposit_kind", sa.String(length=12), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("savings_products", "deposit_kind", schema="household")
    op.drop_column("savings_products", "interest_rate", schema="household")
    op.drop_column("savings_products", "maturity_date", schema="household")
    op.drop_column("savings_products", "opened_on", schema="household")
