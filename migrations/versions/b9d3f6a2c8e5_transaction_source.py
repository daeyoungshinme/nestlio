"""transactions.source: 거래가 어떻게 생겼나(manual | import | recurring)

배우자 지출 하루 요약이 "사람이 방금 손으로 입력한 지출"만 세야 하는데, CSV 가져오기분을 가를 칸이 없었다.
기존 행은 반복거래 연결이 있으면 recurring, 나머지는 manual(지난 가져오기분은 구분할 수 없다 — 요약은 오늘
기록분만 보므로 영향 없음).

Revision ID: b9d3f6a2c8e5
Revises: a6d2b8e4f1c7
Create Date: 2026-11-30 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b9d3f6a2c8e5"
down_revision: Union[str, None] = "a6d2b8e4f1c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("source", sa.String(length=10), server_default="manual", nullable=False),
        schema="household",
    )
    op.execute(
        "UPDATE household.transactions SET source = 'recurring' WHERE recurring_expense_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("transactions", "source", schema="household")
