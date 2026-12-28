"""함께 사기 목록: wish_items, wish_item_votes

새 테이블만 만든다 — 롤백한 옛 코드는 이 테이블을 모른 채 그대로 돈다.

Revision ID: d8f4b2a6c1e9
Revises: c7e3a9f5d2b8
Create Date: 2026-12-28 16:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d8f4b2a6c1e9"
down_revision: str | None = "c7e3a9f5d2b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wish_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("priority", sa.String(length=10), server_default="normal", nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("memo", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="open", nullable=False),
        sa.Column("bought_at", sa.Date(), nullable=True),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column("goal_id", sa.Integer(), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["transaction_id"], ["household.transactions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["goal_id"], ["household.financial_goals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_id"], ["household.users.id"]),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_table(
        "wish_item_votes",
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vote", sa.String(length=10), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["household.wish_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["household.users.id"]),
        sa.PrimaryKeyConstraint("item_id", "user_id"),
        schema="household",
    )


def downgrade() -> None:
    op.drop_table("wish_item_votes", schema="household")
    op.drop_table("wish_items", schema="household")
