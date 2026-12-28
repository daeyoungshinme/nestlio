import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.dates import now_kst

WISH_NAME_MAX_LENGTH = 100
WISH_URL_MAX_LENGTH = 500
WISH_MEMO_MAX_LENGTH = 500


class WishItem(Base):
    """함께 사기 목록의 물건 하나 — 가격·우선순위와 배우자의 의견(`WishItemVote`)으로 살지 상의한다. 샀으면 `bought`
    (가계부에 적은 지출과 잇는다 — `transaction_id`), 안 사기로 했으면 `dropped`. 모아서 살 큰 물건은 장기 목표를 만들어
    잇는다(`goal_id`). 거래·목표를 지우면 연결만 빈다."""

    __tablename__ = "wish_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(WISH_NAME_MAX_LENGTH))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    priority: Mapped[str] = mapped_column(String(10), default="normal", server_default="normal")  # high | normal | low
    url: Mapped[str | None] = mapped_column(String(WISH_URL_MAX_LENGTH), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(WISH_MEMO_MAX_LENGTH), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")  # open | bought | dropped
    bought_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    goal_id: Mapped[int | None] = mapped_column(ForeignKey("financial_goals.id", ondelete="SET NULL"), nullable=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)

    votes: Mapped[list["WishItemVote"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", passive_deletes=True, order_by="WishItemVote.updated_at"
    )


class WishItemVote(Base):
    """배우자가 남긴 의견 — 한 사람에 하나(`like` 좋아요 / `rethink` 다시 생각해요). 올린 사람은 남기지 않는다."""

    __tablename__ = "wish_item_votes"

    item_id: Mapped[int] = mapped_column(ForeignKey("wish_items.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    vote: Mapped[str] = mapped_column(String(10))  # like | rethink
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)
