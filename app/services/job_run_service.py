"""예약 작업 실행 기록(`JobRun`)과 "자동 작업이 멈췄나" 판정.

기록은 `app/routers/internal_jobs.run_job`이 잡 앞뒤로 부른다. 잡 본문과 별개의 자체 세션으로 남기고 **절대 raise하지
않는다** — 기록 실패가 잡을 실패시키거나, 실패한 잡의 세션 상태에 기록이 휩쓸리면 안 된다."""

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.job_run import JobRun

logger = logging.getLogger(__name__)

# 15분마다 도는 잡 — 이게 하루 넘게 성공하지 않았으면 워크플로 전체가 멈춘 것으로 본다.
WATCHED_JOB = "event-reminder-check"
STALE_AFTER = timedelta(hours=24)
ERROR_MAX_LENGTH = 200


def _record(job_name: str, **fields) -> None:
    from app.database import SessionLocal  # 테스트는 conftest가 app.database.SessionLocal을 바꾼다

    try:
        db = SessionLocal()
    except Exception:
        logger.warning("job_run_record_failed job=%s", job_name, exc_info=True)
        return
    try:
        row = db.get(JobRun, job_name)
        if row is None:
            row = JobRun(job_name=job_name)
            db.add(row)
        for key, value in fields.items():
            setattr(row, key, value)
        db.commit()
    except Exception:
        db.rollback()
        logger.warning("job_run_record_failed job=%s", job_name, exc_info=True)
    finally:
        db.close()


def record_start(job_name: str, *, now: datetime) -> None:
    _record(job_name, last_started_at=now)


def record_success(job_name: str, *, now: datetime) -> None:
    _record(job_name, last_succeeded_at=now)


def record_failure(job_name: str, *, now: datetime, error: BaseException) -> None:
    message = f"{type(error).__name__}: {error}" if str(error) else type(error).__name__
    _record(job_name, last_failed_at=now, last_error=message[:ERROR_MAX_LENGTH])


def list_runs(db: Session, job_names: list[str]) -> list[dict]:
    """등록된 잡마다 한 줄 — 한 번도 돌지 않은 잡은 시각이 전부 None."""
    rows = {row.job_name: row for row in db.query(JobRun).filter(JobRun.job_name.in_(job_names))}
    out = []
    for name in job_names:
        row = rows.get(name)
        out.append(
            {
                "job_name": name,
                "last_started_at": row.last_started_at if row else None,
                "last_succeeded_at": row.last_succeeded_at if row else None,
                "last_failed_at": row.last_failed_at if row else None,
                "last_error": row.last_error if row else None,
            }
        )
    return out


def is_stale(db: Session, *, now: datetime) -> bool:
    """`WATCHED_JOB`의 마지막 성공이 `STALE_AFTER`보다 오래됐으면 True. 성공 기록이 아직 없으면(이 기능 배포 직후) False —
    첫 15분 틱 전에 경고가 뜨지 않게. 계속 실패하는 잡은 Actions가 빨간불로 알린다(여기선 멈춤만 본다)."""
    row = db.get(JobRun, WATCHED_JOB)
    if row is None or row.last_succeeded_at is None:
        return False
    return now - row.last_succeeded_at > STALE_AFTER
