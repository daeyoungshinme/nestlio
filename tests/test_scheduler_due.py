from datetime import datetime

import pytest

from app.scheduler import due
from app.scheduler.runner import JOB_REGISTRY


def test_schedule_covers_exactly_the_registered_jobs():
    """빠진 잡은 tick이 영영 부르지 않는다."""
    assert set(due.SCHEDULE) == set(JOB_REGISTRY)


# 2026-12-07은 월요일, 2026-12-01은 화요일
@pytest.mark.parametrize(
    "job,now,last_success,expected",
    [
        ("daily-due-date-check", datetime(2026, 12, 2, 6, 59), datetime(2026, 12, 1, 7, 0), False),
        ("daily-due-date-check", datetime(2026, 12, 2, 7, 0), datetime(2026, 12, 1, 7, 0), True),
        # 전날 몫이 19시간 밀려 새벽에 돌았어도 오늘 07:00 몫은 따로 돈다
        ("daily-due-date-check", datetime(2026, 12, 3, 7, 30), datetime(2026, 12, 3, 2, 8), True),
        ("weekly-summary-email", datetime(2026, 12, 7, 7, 59), datetime(2026, 11, 30, 12, 50), False),
        ("weekly-summary-email", datetime(2026, 12, 7, 8, 0), datetime(2026, 11, 30, 12, 50), True),
        # 월요일을 통째로 놓쳐도 화요일에 돈다
        ("weekly-summary-email", datetime(2026, 12, 8, 3, 0), datetime(2026, 11, 30, 12, 50), True),
        ("monthly-summary-email", datetime(2027, 1, 1, 7, 59), datetime(2026, 12, 1, 20, 20), False),
        ("monthly-summary-email", datetime(2027, 1, 2, 3, 0), datetime(2026, 12, 1, 20, 20), True),
        ("monthly-net-worth-snapshot", datetime(2027, 1, 1, 8, 4), datetime(2026, 12, 1, 20, 40), False),
        ("weekly-backup", datetime(2026, 12, 7, 3, 0), datetime(2026, 11, 30, 8, 23), True),
        ("event-reminder-check", datetime(2026, 12, 2, 9, 0), datetime(2026, 12, 2, 9, 0), True),
        ("monthly-summary-email", datetime(2026, 12, 15, 9, 0), None, True),
    ],
)
def test_is_due(job, now, last_success, expected):
    assert due.is_due(job, now, last_success) is expected


def test_due_jobs_posts_recurring_before_summaries():
    order = due.due_jobs(datetime(2026, 12, 7, 9, 0), {})
    assert order[0] == "daily-due-date-check"
    assert order.index("monthly-net-worth-snapshot") < order.index("monthly-summary-email")
