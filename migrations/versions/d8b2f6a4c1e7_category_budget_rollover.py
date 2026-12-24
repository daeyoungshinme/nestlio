"""예산 이월: categories.budget_rollover

켠 지출 카테고리는 지난달 남은 예산(넘쳤으면 모자란 만큼)을 이번 달 상한에 더한다(budget_service.build_category_rows).
server_default false라 기존 카테고리는 지금처럼 계획 금액이 그대로 상한이다.

Revision ID: d8b2f6a4c1e7
Revises: c3e8a5f1b7d9
Create Date: 2026-12-24 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8b2f6a4c1e7"
down_revision: Union[str, None] = "c3e8a5f1b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "categories",
        sa.Column("budget_rollover", sa.Boolean(), server_default=sa.false(), nullable=False),
        schema="household",
    )


def downgrade() -> None:
    op.drop_column("categories", "budget_rollover", schema="household")
