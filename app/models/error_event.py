from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst


class ErrorEvent(Base):
    """처리 안 된 서버 오류(500)와 실패한 예약 작업 — 같은 자리(`source`)·같은 예외 종류는 한 행에 횟수만 올린다
    (`error_event_service.record`). 외부 오류 추적 서비스 대신 설정 화면·알림함·메일로 알린다."""

    __tablename__ = "error_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    # sha256(source|error_type) 앞 32자 — 메시지는 넣지 않는다(id·금액이 섞이면 같은 오류가 매번 새 행이 된다)
    fingerprint: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    # "GET /api/v1/transactions/{tx_id}"(경로 템플릿) 또는 "job:weekly-backup"
    source: Mapped[str] = mapped_column(String(200))
    error_type: Mapped[str] = mapped_column(String(100))
    last_message: Mapped[str] = mapped_column(String(500), default="")
    last_request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, index=True)
