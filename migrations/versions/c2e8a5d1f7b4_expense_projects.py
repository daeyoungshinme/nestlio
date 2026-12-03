"""expense_projects

지출 묶음(결혼 준비 등) 테이블과 transactions.expense_project_item_id. app/models/expense_project.py 참고.
테이블·nullable 칸 추가뿐이라 기존 행은 바뀌지 않는다.

Revision ID: c2e8a5d1f7b4
Revises: b9d3f6a2c8e5
Create Date: 2026-12-03 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c2e8a5d1f7b4"
down_revision: Union[str, None] = "b9d3f6a2c8e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "expense_projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_table(
        "expense_project_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("budget_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["household.expense_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_expense_project_items_project_id"),
        "expense_project_items",
        ["project_id"],
        unique=False,
        schema="household",
    )
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.add_column(sa.Column("expense_project_item_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "transactions_expense_project_item_id_fkey",
            "expense_project_items",
            ["expense_project_item_id"],
            ["id"],
            referent_schema="household",
        )
        batch_op.create_index(
            batch_op.f("ix_household_transactions_expense_project_item_id"), ["expense_project_item_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.drop_index(batch_op.f("ix_household_transactions_expense_project_item_id"))
        batch_op.drop_constraint("transactions_expense_project_item_id_fkey", type_="foreignkey")
        batch_op.drop_column("expense_project_item_id")
    op.drop_index(
        op.f("ix_household_expense_project_items_project_id"), table_name="expense_project_items", schema="household"
    )
    op.drop_table("expense_project_items", schema="household")
    op.drop_table("expense_projects", schema="household")
