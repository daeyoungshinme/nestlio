"""거래 태그: tags + transaction_tags

거래에 여러 개 붙이는 자유 태그. 이름은 대소문자를 무시하고 하나(name_key 고유), 연결은 (거래, 태그) 복합 PK이고
어느 쪽을 지워도 연결만 사라진다(CASCADE). 새 테이블만 만든다(기존 행 변경 없음).

Revision ID: f7a3c9e1b5d2
Revises: e6b2d8f4a1c7
Create Date: 2026-12-08 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f7a3c9e1b5d2"
down_revision: Union[str, None] = "e6b2d8f4a1c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        sa.Column("name_key", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name_key"),
        schema="household",
    )
    op.create_table(
        "transaction_tags",
        sa.Column("transaction_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["tag_id"], ["household.tags.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transaction_id"], ["household.transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("transaction_id", "tag_id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_transaction_tags_tag_id"),
        "transaction_tags",
        ["tag_id"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_household_transaction_tags_tag_id"), table_name="transaction_tags", schema="household")
    op.drop_table("transaction_tags", schema="household")
    op.drop_table("tags", schema="household")
