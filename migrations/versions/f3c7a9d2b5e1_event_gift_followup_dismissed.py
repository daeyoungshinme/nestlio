"""경조사 일정 넘기기 칸: events.gift_followup_dismissed_at

nullable 칸 하나만 더한다(기존 행 변경 없음 — 롤백한 옛 코드는 칸을 모른 채 그대로 돈다).

Revision ID: f3c7a9d2b5e1
Revises: e8b4c2f6a1d3
Create Date: 2026-12-27 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3c7a9d2b5e1"
down_revision: str | None = "e8b4c2f6a1d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("events", schema="household") as batch_op:
        batch_op.add_column(sa.Column("gift_followup_dismissed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("events", schema="household") as batch_op:
        batch_op.drop_column("gift_followup_dismissed_at")
