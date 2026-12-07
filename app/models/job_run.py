from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class JobRun(Base):
    """예약 작업(`/internal/jobs/*`)의 마지막 시작·성공·실패 시각 — 잡 이름당 한 행(`job_run_service`).

    GitHub은 60일 비활성 저장소의 예약 워크플로를 조용히 끈다. 앱이 이 기록으로 "자동 작업이 멈췄다"를 알아챈다.
    겹쳐서 건너뛴(skipped) 호출은 기록하지 않는다."""

    __tablename__ = "job_runs"

    job_name: Mapped[str] = mapped_column(String(50), primary_key=True)
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_succeeded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_failed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 마지막 성공 뒤 연달아 실패한 횟수 — 성공하면 0. 홈 "자동 작업이 계속 실패해요" 배너(job_run_service.failing_jobs)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
