"""job_runs: 예약 작업별 마지막 시작·성공·실패 시각

GitHub Actions 예약 워크플로가 멈춰도(60일 비활성 자동 해제 등) 앱이 알 방법이 없었다. 새 테이블만 만든다.

Revision ID: a6d2b8e4f1c7
Revises: f5c9a3b7d2e4
Create Date: 2026-11-29 23:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a6d2b8e4f1c7"
down_revision: Union[str, None] = "f5c9a3b7d2e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "job_runs",
        sa.Column("job_name", sa.String(length=50), nullable=False),
        sa.Column("last_started_at", sa.DateTime(), nullable=True),
        sa.Column("last_succeeded_at", sa.DateTime(), nullable=True),
        sa.Column("last_failed_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(length=200), nullable=True),
        sa.PrimaryKeyConstraint("job_name"),
        schema="household",
    )


def downgrade() -> None:
    op.drop_table("job_runs", schema="household")
