import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.event_occurrence_completion import EventOccurrenceCompletion
from app.models.user import User
from app.utils.dates import now_kst


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    frequency: Mapped[str] = mapped_column(String(10), default="once")  # 'once' | 'weekly' | 'monthly' | 'yearly'(2월 29일은 평년 28일)
    recurrence_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reminder_minutes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 담당자 - None이면 "공동"(두 사람 모두 담당). 계좌/저축상품 등의 owner_user_id와 달리 접근 제어용이
    # 아니라 귀속 표시용이다.
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", name="fk_events_assignee_id_users"),
        nullable=True,
    )
    # "nullable timestamp = 상태 마커" 패턴 - 채워지면 완료. 단건 일정 전용이고, 반복 일정은 회차별로
    # occurrence_completions에 기록한다.
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    # 경조사 일정(결혼식·장례식 등) — 누구의 어떤 행사인지. 둘 다 있거나 둘 다 없고, 한 번짜리 일정에만 단다. 행사가 지나도
    # 경조사 장부에 낸 돈이 없으면 홈이 "장부에 적기"를 권한다(`gift_ledger_service.pending_events`).
    gift_person_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    gift_event_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)  # gift_ledger_service.EVENT_KINDS
    # 홈 "장부에 적기"에서 "괜찮아요"로 넘긴 때 — 있으면 낸 돈이 없어도 다시 권하지 않는다(부부 함께).
    gift_followup_dismissed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())

    # users 테이블을 참조하는 FK가 두 개(created_by/assignee_id)라 SQLAlchemy가 자동으로 어느 쪽인지
    # 추론하지 못한다 - 두 관계 모두 foreign_keys를 명시해야 한다.
    creator: Mapped["User"] = relationship(foreign_keys=[created_by], lazy="joined")
    assignee: Mapped["User | None"] = relationship(foreign_keys=[assignee_id], lazy="joined")
    occurrence_completions: Mapped[list["EventOccurrenceCompletion"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
