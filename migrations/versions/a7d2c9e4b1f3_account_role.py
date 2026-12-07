"""account_role

계좌 용도(월급·고정비·생활비·용돈·기타) 칸 추가. 기존 행은 NULL(미지정)로 두고 데이터는 옮기지 않는다.

Revision ID: a7d2c9e4b1f3
Revises: d8b3f6a1c4e9
Create Date: 2026-12-07 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7d2c9e4b1f3"
down_revision: Union[str, None] = "d8b3f6a1c4e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("accounts", schema="household") as batch_op:
        batch_op.add_column(sa.Column("role", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("accounts", schema="household") as batch_op:
        batch_op.drop_column("role")
