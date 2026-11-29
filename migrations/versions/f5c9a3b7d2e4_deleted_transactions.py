"""deleted_transactions: 지운 거래 스냅샷(30일 되돌리기)

거래 삭제가 영구라 실수로 지우면 되돌릴 방법이 없었다. 삭제 직전 값을 JSON으로 남겨 30일 안에 같은 id로
다시 만들 수 있게 한다. 새 테이블만 만든다(기존 행 변경 없음).

Revision ID: f5c9a3b7d2e4
Revises: e4b8f2a6c1d3
Create Date: 2026-11-29 21:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f5c9a3b7d2e4"
down_revision: Union[str, None] = "e4b8f2a6c1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "deleted_transactions",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("deleted_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["deleted_by_id"], ["household.users.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_deleted_transactions_deleted_at"),
        "deleted_transactions",
        ["deleted_at"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_household_deleted_transactions_deleted_at"), table_name="deleted_transactions", schema="household"
    )
    op.drop_table("deleted_transactions", schema="household")
