"""예약 작업 실행부 — 잠금·실행 기록·밀린 작업 따라잡기.

부르는 곳은 셋이다: 트리거의 `POST /internal/jobs/tick`(`run_due`), 수동 실행 `POST /internal/jobs/{job_name}`(`run`),
홈 화면을 연 뒤의 백그라운드(`catch_up_best_effort`)."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.scheduler import due
from app.scheduler.job_lock import job_lock
from app.scheduler.jobs import (
    daily_due_date_check,
    daily_threshold_safety_net,
    event_reminder_check,
    monthly_net_worth_snapshot,
    monthly_summary_email,
    weekly_backup,
    weekly_summary_email,
)
from app.services import error_event_service, job_run_service
from app.utils.dates import now_kst

logger = logging.getLogger("scheduler")

JOB_REGISTRY: dict[str, Callable[[], None]] = {
    "daily-due-date-check": daily_due_date_check,
    "weekly-summary-email": weekly_summary_email,
    "monthly-summary-email": monthly_summary_email,
    "daily-threshold-safety-net": daily_threshold_safety_net,
    "monthly-net-worth-snapshot": monthly_net_worth_snapshot,
    "event-reminder-check": event_reminder_check,
    "weekly-backup": weekly_backup,
}

# 화면을 열 때마다 방금 실패한 작업을 다시 돌리지 않게 — 트리거(tick)는 이 간격과 무관하게 다시 시도한다.
CATCH_UP_RETRY_AFTER = timedelta(hours=1)
# 한 번의 실행이 이보다 오래 걸리지 않는다(트리거 curl은 170초에 끊는다) — `_last_success`가 남은 옛 시작 시각을 가려낸다.
MAX_RUN_DURATION = timedelta(hours=1)


@dataclass
class JobResult:
    job: str
    # skipped: 같은 잡이 이미 도는 중이거나, 잠금을 기다리는 사이 다른 실행이 끝냈다
    status: Literal["ok", "skipped", "failed"]
    error: Exception | None = None


def run(job_name: str, *, only_if_due: bool = False) -> JobResult:
    """잡 하나를 잠그고 실행해 결과를 기록한다. 잡의 예외는 던지지 않고 결과에 담는다. `only_if_due`면 잠금을 잡은 뒤
    마지막 성공을 다시 읽어, 겹친 호출이 방금 끝낸 잡을 또 돌리지 않는다."""
    with job_lock(job_name) as acquired:
        if not acquired:
            return JobResult(job_name, "skipped")
        if only_if_due and not due.is_due(job_name, now_kst(), _last_success(_rows()).get(job_name)):
            return JobResult(job_name, "skipped")
        # 기록은 자체 세션·best-effort(job_run_service) — 기록 실패가 잡을 막지 않는다. skipped는 남기지 않는다.
        job_run_service.record_start(job_name, now=now_kst())
        try:
            JOB_REGISTRY[job_name]()
        except Exception as exc:
            failed_at = now_kst()
            job_run_service.record_failure(job_name, now=failed_at, error=exc)
            # 최근 오류 목록·알림함·메일(같은 잡의 같은 예외는 하루 한 번) — 둘 다 raise하지 않는다
            notice = error_event_service.record(f"job:{job_name}", exc, now=failed_at)
            if notice is not None:
                error_event_service.send_notice_best_effort(notice)
            return JobResult(job_name, "failed", exc)
        # 잠금 안에서 기록한다 — 풀고 나서 쓰면 그 틈의 겹친 tick이 아직 밀린 것으로 보고 다시 돌린다.
        job_run_service.record_success(job_name, now=now_kst())
    return JobResult(job_name, "ok")


def run_due() -> list[JobResult]:
    """밀린 작업을 `due.SCHEDULE` 순서로 모두 돌린다. 하나가 실패해도 나머지는 돈다."""
    return [run(name, only_if_due=True) for name in due.due_jobs(now_kst(), _last_success(_rows()))]


def catch_up_best_effort() -> None:
    """홈 화면 응답 뒤 BackgroundTasks — 트리거가 밀려도 앱을 쓰면 반복거래가 기록되게. 절대 raise하지 않는다.
    부를 때마다 도는 잡(일정 리마인더)은 뺀다: 돌리면 트리거가 멈춰도 마지막 성공이 갱신돼 "자동 작업이 멈췄어요"
    배너(`job_run_service.is_stale`)가 뜨지 않는다."""
    try:
        for name in _catch_up_jobs(now_kst()):
            run(name, only_if_due=True)
    except Exception:
        logger.exception("밀린 예약 작업 따라잡기 실패")


def catch_up_pending() -> bool:
    """`catch_up_best_effort`가 돌릴 잡이 있는지 — 홈이 따라잡기 뒤 화면을 한 번 다시 받을지 정한다(bootstrap
    `catch_up_scheduled`). 매번 다시 받으면 잠든 서버를 또 깨운다. 실패하면 False(raise 안 함)."""
    try:
        return bool(_catch_up_jobs(now_kst()))
    except Exception:
        logger.exception("밀린 예약 작업 확인 실패")
        return False


def _catch_up_jobs(now: datetime) -> list[str]:
    rows = _rows()
    failures = {row["job_name"]: row["last_failed_at"] for row in rows}
    return [
        name
        for name in due.due_jobs(now, _last_success(rows))
        if due.SCHEDULE[name] is not None and not _failed_recently(failures.get(name), now)
    ]


def _failed_recently(last_failed_at: datetime | None, now: datetime) -> bool:
    return last_failed_at is not None and now - last_failed_at < CATCH_UP_RETRY_AFTER


def _rows() -> list[dict]:
    from app.database import SessionLocal  # 테스트는 conftest가 app.database.SessionLocal을 바꾼다

    db = SessionLocal()
    try:
        return job_run_service.list_runs(db, list(JOB_REGISTRY))
    finally:
        db.close()


def _last_success(rows: list[dict]) -> dict[str, datetime | None]:
    """잡별 마지막으로 성공한 실행의 기준 시각. 시작 시각이 더 이르면 그것을 쓴다 — 19:59에 시작해 20:01에 끝난 실행이
    20:00 예정분을 한 것으로 치지 않게(마지막 실행이 실패했으면 시작이 더 늦으므로 성공 시각이 남는다). 단 성공보다
    `MAX_RUN_DURATION` 넘게 이른 시작은 그 실행의 것이 아니다 — 시작 기록(best-effort)이 실패해 지난 회차 값이 남은
    것이라, 그대로 쓰면 방금 성공한 잡이 tick마다 다시 돈다."""
    out: dict[str, datetime | None] = {}
    for row in rows:
        started, succeeded = row["last_started_at"], row["last_succeeded_at"]
        if started and succeeded and started <= succeeded and succeeded - started <= MAX_RUN_DURATION:
            out[row["job_name"]] = started
        else:
            out[row["job_name"]] = succeeded
    return out
