"""밀린 예약 작업 판정 — "가장 최근에 지난 예정 시각 이후로 성공한 적이 있나"만 본다.

트리거(GitHub Actions cron 등)는 몇 시간씩 밀리거나 건너뛴다. 그래서 "지금 무슨 요일·며칠인가"가 아니라 예정 시각과
마지막 성공을 비교해, 언제 깨워도 그때까지 밀린 작업이 한 번씩 돌게 한다. DB를 모르는 순수 함수다."""

from collections.abc import Callable, Mapping
from datetime import datetime, time, timedelta

from app.services.notification_inbox_service import PARTNER_DAILY_SPENDING_CUTOFF


def last_daily(now: datetime, at: time) -> datetime:
    """`now` 이전(같은 시각 포함) 가장 최근의 매일 `at`."""
    slot = datetime.combine(now.date(), at)
    return slot if slot <= now else slot - timedelta(days=1)


def last_monday(now: datetime, at: time) -> datetime:
    slot = datetime.combine(now.date() - timedelta(days=now.weekday()), at)
    return slot if slot <= now else slot - timedelta(days=7)


def last_first_of_month(now: datetime, at: time) -> datetime:
    slot = datetime.combine(now.date().replace(day=1), at)
    if slot <= now:
        return slot
    return datetime.combine((slot.date() - timedelta(days=1)).replace(day=1), at)


# 잡 이름 → 가장 최근 예정 시각(KST). None이면 부를 때마다 돈다. 순서가 실행 순서다 — 반복거래를 먼저 기록해야 순자산
# 기록과 요약 메일에 들어간다. 키는 runner.JOB_REGISTRY와 같아야 한다(tests/test_scheduler_due.py).
SCHEDULE: dict[str, Callable[[datetime], datetime] | None] = {
    "daily-due-date-check": lambda now: last_daily(now, time(7, 0)),
    "monthly-net-worth-snapshot": lambda now: last_first_of_month(now, time(8, 5)),
    "monthly-summary-email": lambda now: last_first_of_month(now, time(8, 0)),
    "weekly-summary-email": lambda now: last_monday(now, time(8, 0)),
    "daily-threshold-safety-net": lambda now: last_daily(now, PARTNER_DAILY_SPENDING_CUTOFF),
    "event-reminder-check": None,
    "weekly-backup": lambda now: last_monday(now, time(3, 0)),
}


def is_due(job_name: str, now: datetime, last_success: datetime | None) -> bool:
    slot_of = SCHEDULE[job_name]
    return slot_of is None or last_success is None or last_success < slot_of(now)


def due_jobs(now: datetime, last_success: Mapping[str, datetime | None]) -> list[str]:
    return [name for name in SCHEDULE if is_due(name, now, last_success.get(name))]
