from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst


class DuplicateDismissal(Base):
    """"두 번 적은 내역" 후보에서 부부가 "둘 다 맞아요"로 넘긴 거래 쌍 — 다시 묻지 않는다(가구 공유).
    작은 id가 `first_id`다. 어느 쪽 거래를 지워도 기록이 함께 사라진다(CASCADE)."""

    __tablename__ = "duplicate_dismissals"

    first_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    second_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
