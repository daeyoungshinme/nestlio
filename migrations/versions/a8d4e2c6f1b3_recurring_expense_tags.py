"""반복거래 태그: recurring_expense_tags

반복거래에 태그를 붙여 자동 생성 거래에 같은 태그를 넘긴다. 연결은 (반복거래, 태그) 복합 PK이고 어느 쪽을 지워도
연결만 사라진다(CASCADE). 새 테이블만 만든다(기존 행 변경 없음).

Revision ID: a8d4e2c6f1b3
Revises: f7a3c9e1b5d2
Create Date: 2026-12-08 15:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a8d4e2c6f1b3"
down_revision: Union[str, None] = "f7a3c9e1b5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "recurring_expense_tags",
        sa.Column("recurring_expense_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["recurring_expense_id"], ["household.recurring_expenses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["household.tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("recurring_expense_id", "tag_id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_recurring_expense_tags_tag_id"),
        "recurring_expense_tags",
        ["tag_id"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_household_recurring_expense_tags_tag_id"), table_name="recurring_expense_tags", schema="household"
    )
    op.drop_table("recurring_expense_tags", schema="household")
