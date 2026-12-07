"""recurring_expenses: account_id·card_id·owner_user_id·payment_method

반복거래로 자동 생성한 거래에 계좌·카드·쓴 사람이 비어 월세·통신비가 계좌 잔액에서 빠지지 않고 부부별 집계에선
"공통"으로 잡혔다. 반복거래에 칸을 두고 생성 때 거래로 넘긴다. 칸 추가만 — 기존 행은 NULL(지금과 같은 동작).

Revision ID: d5a9e3c7f2b8
Revises: c4f8a2d6e1b9
Create Date: 2026-12-07 23:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d5a9e3c7f2b8"
down_revision: Union[str, None] = "c4f8a2d6e1b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FOREIGN_KEYS = (
    ("fk_recurring_expenses_account_id_accounts", "accounts", "account_id"),
    ("fk_recurring_expenses_card_id_cards", "cards", "card_id"),
    ("fk_recurring_expenses_owner_user_id_users", "users", "owner_user_id"),
)


def upgrade() -> None:
    op.add_column("recurring_expenses", sa.Column("account_id", sa.Integer(), nullable=True), schema="household")
    op.add_column("recurring_expenses", sa.Column("card_id", sa.Integer(), nullable=True), schema="household")
    op.add_column(
        "recurring_expenses",
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="household",
    )
    op.add_column(
        "recurring_expenses", sa.Column("payment_method", sa.String(length=50), nullable=True), schema="household"
    )
    for name, referent, column in _FOREIGN_KEYS:
        op.create_foreign_key(
            name,
            "recurring_expenses",
            referent,
            [column],
            ["id"],
            source_schema="household",
            referent_schema="household",
        )


def downgrade() -> None:
    for name, _referent, _column in _FOREIGN_KEYS:
        op.drop_constraint(name, "recurring_expenses", schema="household", type_="foreignkey")
    for column in ("payment_method", "owner_user_id", "card_id", "account_id"):
        op.drop_column("recurring_expenses", column, schema="household")
