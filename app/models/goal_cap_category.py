from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class GoalCapCategory(Base):
    """지출 상한 챌린지(FinancialGoal.challenge_metric="category_cap")가 묶은 카테고리 — 그 카테고리들의 기간 중 지출 합을
    상한(`required_amount`)과 견준다(goal_progress_service). 읽을 때는 목표 관계로 따라가지 않고 상한 챌린지 id로 한 번에
    읽는다(`_cap_spent` — 목표 목록마다 쿼리가 늘지 않게)."""

    __tablename__ = "financial_goal_categories"

    goal_id: Mapped[int] = mapped_column(ForeignKey("financial_goals.id", ondelete="CASCADE"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True)
