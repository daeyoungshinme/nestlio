"""연금저축·IRP 표시: savings_products.pension_type

nullable — 기존 행은 그대로 두고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: e4c9a1d7b2f6
Revises: d3b8e6f1a7c2
Create Date: 2026-12-12 23:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4c9a1d7b2f6"
down_revision: Union[str, None] = "d3b8e6f1a7c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("savings_products", sa.Column("pension_type", sa.String(length=10), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("savings_products", "pension_type", schema="household")
