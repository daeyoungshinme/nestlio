"""경조사 일정 칸: events.gift_person_name·gift_event_kind

nullable 칸 둘만 더한다(기존 행 변경 없음 — 롤백한 옛 코드는 칸을 모른 채 그대로 돈다).

Revision ID: e8b4c2f6a1d3
Revises: d2a6e8c4f1b3
Create Date: 2026-12-26 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e8b4c2f6a1d3"
down_revision: str | None = "d2a6e8c4f1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("events", schema="household") as batch_op:
        batch_op.add_column(sa.Column("gift_person_name", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("gift_event_kind", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("events", schema="household") as batch_op:
        batch_op.drop_column("gift_event_kind")
        batch_op.drop_column("gift_person_name")
