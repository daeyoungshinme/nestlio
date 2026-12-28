"""무지출 챌린지 칸: financial_goals.challenge_metric·target_days

칸 둘만 더한다 — challenge_metric은 server_default "amount"라 기존 챌린지는 그대로 금액 챌린지다(롤백한 옛 코드는
칸을 모른 채 그대로 돈다).

Revision ID: a4c8e2f6b1d9
Revises: f3c7a9d2b5e1
Create Date: 2026-12-28 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4c8e2f6b1d9"
down_revision: str | None = "f3c7a9d2b5e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("financial_goals", schema="household") as batch_op:
        batch_op.add_column(sa.Column("challenge_metric", sa.String(length=20), server_default="amount", nullable=False))
        batch_op.add_column(sa.Column("target_days", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("financial_goals", schema="household") as batch_op:
        batch_op.drop_column("target_days")
        batch_op.drop_column("challenge_metric")
