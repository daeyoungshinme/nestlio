"""금액이 매번 다른 반복거래: recurring_expenses.amount_varies, transactions.amount_estimated

server_default가 있어 기존 행은 모두 false이고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: d9b2e6f4a1c8
Revises: c5e8a3b1d7f4
Create Date: 2026-12-15 09:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d9b2e6f4a1c8"
down_revision: Union[str, None] = "c5e8a3b1d7f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recurring_expenses",
        sa.Column("amount_varies", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="household",
    )
    op.add_column(
        "transactions",
        sa.Column("amount_estimated", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="household",
    )


def downgrade() -> None:
    op.drop_column("transactions", "amount_estimated", schema="household")
    op.drop_column("recurring_expenses", "amount_varies", schema="household")
