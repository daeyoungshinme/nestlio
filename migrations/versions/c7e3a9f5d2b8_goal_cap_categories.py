"""지출 상한 챌린지: 챌린지가 묶은 카테고리 financial_goal_categories

새 테이블만 만든다 — 상한 챌린지는 financial_goals.challenge_metric="category_cap"(칸은 a4c8e2f6b1d9에서 이미 있음)와
상한 금액 required_amount로 저장된다. 롤백한 옛 코드는 이 테이블을 모른 채 그대로 돈다.

Revision ID: c7e3a9f5d2b8
Revises: a4c8e2f6b1d9
Create Date: 2026-12-28 14:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7e3a9f5d2b8"
down_revision: str | None = "a4c8e2f6b1d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "financial_goal_categories",
        sa.Column("goal_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["goal_id"], ["household.financial_goals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["household.categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("goal_id", "category_id"),
        schema="household",
    )


def downgrade() -> None:
    op.drop_table("financial_goal_categories", schema="household")
