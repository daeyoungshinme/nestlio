"""홈·가계부 집계용 인덱스

transactions(category_id)·(owner_user_id)·(recurring_expense_id)·(type, transaction_date)와 notification_log(sent_at).
홈 한 요청에 거래를 카테고리·쓴 사람·유형+기간으로 여러 번 거르는데 인덱스가 없었다. 인덱스 추가만 — 데이터는 그대로.

Revision ID: e6b2d8f4a1c7
Revises: d5a9e3c7f2b8
Create Date: 2026-12-07 23:30:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "e6b2d8f4a1c7"
down_revision: Union[str, None] = "d5a9e3c7f2b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEXES = (
    ("ix_household_transactions_category_id", "transactions", ["category_id"]),
    ("ix_household_transactions_owner_user_id", "transactions", ["owner_user_id"]),
    ("ix_household_transactions_recurring_expense_id", "transactions", ["recurring_expense_id"]),
    ("ix_household_transactions_type_transaction_date", "transactions", ["type", "transaction_date"]),
    ("ix_household_notification_log_sent_at", "notification_log", ["sent_at"]),
)


def upgrade() -> None:
    for name, table, columns in _INDEXES:
        op.create_index(name, table, columns, unique=False, schema="household")


def downgrade() -> None:
    for name, table, _columns in _INDEXES:
        op.drop_index(name, table_name=table, schema="household")
