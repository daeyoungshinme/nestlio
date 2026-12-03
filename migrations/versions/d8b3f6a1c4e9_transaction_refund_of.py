"""transaction_refund_of

환불 거래가 가리키는 원 거래(transactions.refund_of_id, 원 거래를 지우면 NULL). nullable 칸 추가뿐이라 기존 행은 바뀌지 않는다.

Revision ID: d8b3f6a1c4e9
Revises: c2e8a5d1f7b4
Create Date: 2026-12-03 21:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8b3f6a1c4e9"
down_revision: Union[str, None] = "c2e8a5d1f7b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.add_column(sa.Column("refund_of_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "transactions_refund_of_id_fkey",
            "transactions",
            ["refund_of_id"],
            ["id"],
            referent_schema="household",
            ondelete="SET NULL",
        )
        batch_op.create_index(batch_op.f("ix_household_transactions_refund_of_id"), ["refund_of_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema="household") as batch_op:
        batch_op.drop_index(batch_op.f("ix_household_transactions_refund_of_id"))
        batch_op.drop_constraint("transactions_refund_of_id_fkey", type_="foreignkey")
        batch_op.drop_column("refund_of_id")
