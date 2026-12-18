"""미리 적은 거래의 id: recurring_expenses.recorded_transaction_id

그 거래가 남아 있는 동안 회차를 되살려 두 번 적히지 않게 확인하는 데 쓴다. 거래가 반복거래를 이미 FK로 가리켜, 서로
물리지 않도록 FK 없는 칸으로 둔다. nullable이라 기존 행은 바뀌지 않는다.

Revision ID: a9c4e7b2d6f1
Revises: f6b1d8a3c5e2
Create Date: 2026-12-17 09:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a9c4e7b2d6f1"
down_revision: Union[str, None] = "f6b1d8a3c5e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "recurring_expenses", sa.Column("recorded_transaction_id", sa.Integer(), nullable=True), schema="household"
    )


def downgrade() -> None:
    op.drop_column("recurring_expenses", "recorded_transaction_id", schema="household")
