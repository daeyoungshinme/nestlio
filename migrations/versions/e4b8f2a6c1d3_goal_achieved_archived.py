"""financial_goals: achieved_on(처음 목표금액에 닿은 날), archived_at(보관 시각)

목표를 다 모아도 달성 상태가 저장되지 않아 보관·축하·자금원 연결 해제 같은 후속 흐름이 없었다. 둘 다 nullable로
추가만 한다 — 기존 목표의 achieved_on은 배포 뒤 첫 20:00 안전망(check_all_goal_milestones)이 진행금액으로 채운다
(마이그레이션에서 진행금액을 계산하려면 연동 잔액·growlio 값이 필요해 여기서 하지 않는다).

Revision ID: e4b8f2a6c1d3
Revises: d3a7e1c5b9f2
Create Date: 2026-11-29 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4b8f2a6c1d3"
down_revision: Union[str, None] = "d3a7e1c5b9f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("financial_goals", sa.Column("achieved_on", sa.Date(), nullable=True), schema="household")
    op.add_column("financial_goals", sa.Column("archived_at", sa.DateTime(), nullable=True), schema="household")


def downgrade() -> None:
    op.drop_column("financial_goals", "archived_at", schema="household")
    op.drop_column("financial_goals", "achieved_on", schema="household")
