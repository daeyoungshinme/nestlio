"""대출 상환 연결: transactions에 loan_id·loan_principal, recurring_expenses에 loan_id

모두 nullable — 기존 거래·반복거래는 연결 없이 그대로 두고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: c7f2a9e4b1d8
Revises: b5e1c7d3a9f4
Create Date: 2026-12-12 21:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c7f2a9e4b1d8"
down_revision: Union[str, None] = "b5e1c7d3a9f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("transactions", "recurring_expenses"):
        op.add_column(table, sa.Column("loan_id", sa.Integer(), nullable=True), schema="household")
        op.create_foreign_key(
            f"fk_{table}_loan_id_loans", table, "loans", ["loan_id"], ["id"],
            source_schema="household", referent_schema="household",
        )
    op.add_column("transactions", sa.Column("loan_principal", sa.Numeric(12, 2), nullable=True), schema="household")
    op.create_index("ix_household_transactions_loan_id", "transactions", ["loan_id"], schema="household")


def downgrade() -> None:
    op.drop_index("ix_household_transactions_loan_id", table_name="transactions", schema="household")
    op.drop_column("transactions", "loan_principal", schema="household")
    for table in ("recurring_expenses", "transactions"):
        op.drop_constraint(f"fk_{table}_loan_id_loans", table, schema="household", type_="foreignkey")
        op.drop_column(table, "loan_id", schema="household")
