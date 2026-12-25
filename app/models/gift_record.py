import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst

PERSON_NAME_MAX_LENGTH = 50
RELATION_MAX_LENGTH = 30
GIFT_MEMO_MAX_LENGTH = 200


class GiftRecord(Base):
    """경조사 장부 한 줄 — 누구에게 얼마를 냈는지(`given`)·받았는지(`received`). 사람은 따로 테이블 없이 이름으로 묶는다
    (`gift_ledger_service.name_key`). 낸 돈은 가계부 지출과 이을 수 있고(`transaction_id`, 한 거래는 한 기록에만), 거래를
    지우면 연결만 비운다 — 거래를 되살려도 다시 잇지 않는다."""

    __tablename__ = "gift_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    direction: Mapped[str] = mapped_column(String(10))  # 'given' | 'received'
    person_name: Mapped[str] = mapped_column(String(PERSON_NAME_MAX_LENGTH), index=True)
    relation: Mapped[str | None] = mapped_column(String(RELATION_MAX_LENGTH), nullable=True)
    event_kind: Mapped[str] = mapped_column(String(20))  # 'wedding' | 'funeral' | 'first_birthday' | 'other'
    event_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # 누구 쪽 손님인지(나/배우자) — null은 공통(둘 다 아는 사람)
    side_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(GIFT_MEMO_MAX_LENGTH), nullable=True)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)
