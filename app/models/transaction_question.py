import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import User
from app.utils.dates import now_kst

QUESTION_MAX_LENGTH = 200


class TransactionQuestion(Base):
    """거래 하나를 두고 배우자에게 묻는 질문("이거 뭐야?")과 답. 열린 질문(`resolved_at` 없음)은 거래당 하나
    (`transaction_question_service.ask`가 409로 막는다). 거래를 지우면 함께 사라지고(CASCADE), 거래를 되살려도
    질문은 돌아오지 않는다."""

    __tablename__ = "transaction_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), index=True)
    asked_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(String(QUESTION_MAX_LENGTH))
    answer: Mapped[str | None] = mapped_column(String(QUESTION_MAX_LENGTH), nullable=True)
    answered_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    asked_by: Mapped["User"] = relationship(foreign_keys=[asked_by_id], lazy="joined")
    answered_by: Mapped["User | None"] = relationship(foreign_keys=[answered_by_id], lazy="joined")
