import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import User
from app.utils.dates import now_kst


class DeletedTransaction(Base):
    """지운 거래의 스냅샷 — 30일 동안 되돌릴 수 있게(`transaction_trash_service.restore_deleted`).

    id는 지운 거래의 id를 그대로 쓴다(자동 증가 아님) — 되돌리면 같은 id로 다시 만들고 이 행을 지운다.
    `snapshot`은 거래 컬럼 값(금액은 문자열, 날짜는 ISO)과 목록 표시용 `category_name`. 거래·카테고리 등과
    FK로 묶지 않는다(참조가 그 사이 사라져도 스냅샷은 남아야 한다). 30일이 지나면 `daily-due-date-check`가 지운다."""

    __tablename__ = "deleted_transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    snapshot: Mapped[dict] = mapped_column(JSON)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    deleted_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), index=True)

    deleted_by: Mapped["User | None"] = relationship(lazy="joined")
