"""error_events: 처리 안 된 서버 오류·실패한 예약 작업 기록

외부 오류 추적 서비스 없이 500과 잡 실패를 설정 화면·알림함·메일로 알리려고 남긴다. 같은 자리·같은 예외 종류는
한 행(fingerprint 고유)에 횟수만 올린다. 새 테이블만 만든다(기존 행 변경 없음).

Revision ID: b3e7f1a9c5d2
Revises: a7d2c9e4b1f3
Create Date: 2026-12-07 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3e7f1a9c5d2"
down_revision: Union[str, None] = "a7d2c9e4b1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "error_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=False),
        sa.Column("error_type", sa.String(length=100), nullable=False),
        sa.Column("last_message", sa.String(length=500), nullable=False),
        sa.Column("last_request_id", sa.String(length=64), nullable=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema="household",
    )
    op.create_index(
        op.f("ix_household_error_events_fingerprint"),
        "error_events",
        ["fingerprint"],
        unique=True,
        schema="household",
    )
    op.create_index(
        op.f("ix_household_error_events_last_seen_at"),
        "error_events",
        ["last_seen_at"],
        unique=False,
        schema="household",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_household_error_events_last_seen_at"), table_name="error_events", schema="household")
    op.drop_index(op.f("ix_household_error_events_fingerprint"), table_name="error_events", schema="household")
    op.drop_table("error_events", schema="household")
