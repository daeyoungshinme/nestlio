"""주택 관련 소득공제 표시: savings_products.is_housing_subscription, loans.is_jeonse

server_default가 있어 기존 행은 모두 false이고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: f5d1b3c8a9e4
Revises: e4c9a1d7b2f6
Create Date: 2026-12-12 23:50:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f5d1b3c8a9e4"
down_revision: Union[str, None] = "e4c9a1d7b2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "savings_products",
        sa.Column("is_housing_subscription", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="household",
    )
    op.add_column(
        "loans",
        sa.Column("is_jeonse", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="household",
    )


def downgrade() -> None:
    op.drop_column("loans", "is_jeonse", schema="household")
    op.drop_column("savings_products", "is_housing_subscription", schema="household")
