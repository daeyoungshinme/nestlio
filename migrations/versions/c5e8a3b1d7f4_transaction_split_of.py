"""거래 나누기 — 떼어 낸 조각이 나누기 전의 거래를 가리키는 transactions.split_of_id

nullable이라 기존 행은 비어 있고, 옛 코드도 새 칸을 모른 채 동작한다.

Revision ID: c5e8a3b1d7f4
Revises: b4d7f2a9c6e3
Create Date: 2026-12-14 20:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c5e8a3b1d7f4"
down_revision: Union[str, None] = "b4d7f2a9c6e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("split_of_id", sa.Integer(), nullable=True), schema="household")
    op.create_index(
        op.f("ix_household_transactions_split_of_id"), "transactions", ["split_of_id"], schema="household"
    )
    op.create_foreign_key(
        "fk_transactions_split_of_id_transactions",
        "transactions",
        "transactions",
        ["split_of_id"],
        ["id"],
        source_schema="household",
        referent_schema="household",
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_transactions_split_of_id_transactions", "transactions", schema="household", type_="foreignkey"
    )
    op.drop_index(
        op.f("ix_household_transactions_split_of_id"), table_name="transactions", schema="household"
    )
    op.drop_column("transactions", "split_of_id", schema="household")
