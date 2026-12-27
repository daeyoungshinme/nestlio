from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst


class NotificationLog(Base):
    __tablename__ = "notification_log"
    # 알림 중복 방지 조회(notification_log_service.already_sent: 종류 + 기간 키 + 대상)가 매 예약 잡·거래 저장마다
    # 돈다 — 기록은 계속 쌓이기만 하므로 전체 스캔이 되지 않게.
    __table_args__ = (Index("ix_household_notification_log_dedup", "notif_type", "year_month", "related_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    notif_type: Mapped[str] = mapped_column(String(30))
    # 'email_weekly' | 'email_monthly' | 'threshold_alert' | 'event_reminder' | 'goal_milestone'
    # | 'challenge_success' | 'goal_cheer' | 'savings_pace_reminder' | 'partner_saving' | 'partner_daily_spending' | 'allowance_alert' | 'settlement_reminder' | 'insurance_renewal' | 'recurring_reminder' | 'savings_maturity' | 'loan_maturity' | 'low_balance' | 'deduction_deadline' | 'loan_paid_off' | 'todo' | 'event_change' | 'year_review' | 'big_expense' | 'gift_event_upcoming' — on/off 토글은 app/services/notification_settings_service.py 참고.
    related_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    related_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # dedupe key: 'YYYY-MM' for monthly/threshold notifs, 'YYYY-MM-DD' (week start) for weekly,
    # full ISO datetime for event_reminder (one dedupe entry per occurrence), 초 단위 ISO datetime for
    # goal_cheer (dedupe 없음) — 20자 상한이라 마이크로초를 붙이면 안 된다
    year_month: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # 알림함 목록이 최근 순으로 읽는다(notification_inbox_service)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), index=True)
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
