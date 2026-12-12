"""거치식 대출의 거치 기간: loans.grace_months

nullable — 기존 행은 그대로 두고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: d3b8e6f1a7c2
Revises: c7f2a9e4b1d8
Create Date: 2026-12-12 22:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d3b8e6f1a7c2"
down_revision: Union[str, None] = "c7f2a9e4b1d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("loans", sa.Column("grace_months", sa.Integer(), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("loans", "grace_months", schema="household")
