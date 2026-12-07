"""예약 작업 실행 기록(`JobRun`)과 "자동 작업이 멈췄나" 판정.

기록은 `app/scheduler/runner.run`이 잡 앞뒤로 부른다. 잡 본문과 별개의 자체 세션으로 남기고 **절대 raise하지
않는다** — 기록 실패가 잡을 실패시키거나, 실패한 잡의 세션 상태에 기록이 휩쓸리면 안 된다."""

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.job_run import JobRun

logger = logging.getLogger(__name__)

# 트리거가 부를 때마다 도는 잡 — 이게 하루 넘게 성공하지 않았으면 워크플로 전체가 멈춘 것으로 본다.
WATCHED_JOB = "event-reminder-check"
STALE_AFTER = timedelta(hours=24)
ERROR_MAX_LENGTH = 200
# 이만큼 연달아 실패하면 홈에 알린다. 실패한 잡은 다음 tick(pg_cron은 하루 네 번)과 화면 따라잡기(1시간 뒤)가 다시
# 시도하므로 두 번째 실패는 보통 몇 시간 안이다 — 한 번은 일시 오류일 수 있어 기다린다.
FAILING_AFTER = 2


def _record(job_name: str, *, count_failure: bool = False, **fields) -> None:
    from app.database import SessionLocal  # 테스트는 conftest가 app.database.SessionLocal을 바꾼다

    try:
        db = SessionLocal()
    except Exception:
        logger.warning("job_run_record_failed job=%s", job_name, exc_info=True)
        return
    try:
        row = db.get(JobRun, job_name)
        if count_failure:
            # 읽은 값에 더하지 않고 SQL에서 더한다(새 행이면 1)
            fields["consecutive_failures"] = 1 if row is None else JobRun.consecutive_failures + 1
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
    _record(job_name, last_succeeded_at=now, consecutive_failures=0)


def record_failure(job_name: str, *, now: datetime, error: BaseException) -> None:
    message = f"{type(error).__name__}: {error}" if str(error) else type(error).__name__
    _record(job_name, count_failure=True, last_failed_at=now, last_error=message[:ERROR_MAX_LENGTH])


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
                "consecutive_failures": row.consecutive_failures if row else 0,
            }
        )
    return out


def is_stale(db: Session, *, now: datetime) -> bool:
    """`WATCHED_JOB`의 마지막 성공이 `STALE_AFTER`보다 오래됐으면 True — 트리거 자체가 멈췄다. 성공 기록이 아직 없으면(이
    기능 배포 직후) False — 첫 호출 전에 경고가 뜨지 않게. 트리거는 도는데 잡이 계속 실패하는 경우는 `failing_jobs`가 본다."""
    row = db.get(JobRun, WATCHED_JOB)
    if row is None or row.last_succeeded_at is None:
        return False
    return now - row.last_succeeded_at > STALE_AFTER


def failing_jobs(db: Session) -> list[str]:
    """`FAILING_AFTER`번 이상 연달아 실패한 잡 이름(이름순). 주 트리거 pg_cron의 500은 아무도 받아보지 않으므로
    홈 배너로 알린다(bootstrap `failing_jobs`). 잡을 없애도 남은 행이 뜨지 않게 화면은 아는 잡만 그린다."""
    return [
        name
        for (name,) in db.query(JobRun.job_name)
        .filter(JobRun.consecutive_failures >= FAILING_AFTER)
        .order_by(JobRun.job_name)
    ]
