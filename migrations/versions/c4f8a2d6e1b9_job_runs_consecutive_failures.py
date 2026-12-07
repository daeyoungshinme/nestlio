"""job_runs.consecutive_failures: 예약 작업 연속 실패 횟수

트리거는 도는데 잡이 계속 실패하면(예: 백업 버킷 설정 오류) 홈에 알리려고 센다. 기존 행은 0으로 시작한다
(지금 실패 중인 잡도 다음 실패부터 센다).

Revision ID: c4f8a2d6e1b9
Revises: b3e7f1a9c5d2
Create Date: 2026-12-07 20:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4f8a2d6e1b9"
down_revision: Union[str, None] = "b3e7f1a9c5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("job_runs", schema="household") as batch_op:
        batch_op.add_column(sa.Column("consecutive_failures", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("job_runs", schema="household") as batch_op:
        batch_op.drop_column("consecutive_failures")
