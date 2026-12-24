"""반복 내역 미리 알림 — 적힐 날(주말·공휴일이면 옮긴 날)의 reminder_days_before일 전부터 회차마다 한 번, 알림함에만."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.notification_log import NotificationLog
from app.services import (
    account_service,
    notification_reminder_service,
    notification_settings_service,
    recurring_service,
)

D = Decimal
check = notification_reminder_service.check_recurring_reminders


@pytest.fixture
def setup(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    account = account_service.create_account(db, name="생활비 통장", account_type="bank", initial_balance=D("0"))

    def add(name="월세", start=date(2026, 7, 20), category="rent", **kw):
        kw.setdefault("account_id", account.id)
        return recurring_service.create_recurring(
            db, name, seeded_db[category].id, D(kw.pop("amount", "500000")), "monthly", start, seeded_db["user"].id, **kw
        )

    return db, seeded_db["user"], add


def _logs(db):
    return (
        db.query(NotificationLog)
        .filter(NotificationLog.notif_type == "recurring_reminder")
        .order_by(NotificationLog.id)
        .all()
    )


def test_reminds_once_from_the_lead_days(setup):
    db, _, add = setup
    recurring = add(reminder_days_before=3)
    assert check(db, today=date(2026, 7, 16)) == 0  # 나흘 전
    assert check(db, today=date(2026, 7, 17)) == 1
    assert check(db, today=date(2026, 7, 18)) == 0  # 같은 회차는 한 번만

    [log] = _logs(db)
    assert (log.year_month, log.related_type, log.related_id) == ("2026-07-20", "recurring_expense", recurring.id)
    assert log.detail == "월세 500,000원이 3일 뒤(7월 20일) 생활비 통장에서 나가요. 통장 잔액을 확인해 두세요."

    # 다음 달 회차는 다시 알린다(자동 기록이 기한을 넘긴 뒤)
    recurring_service.generate_due_transactions(db, today=date(2026, 7, 20))
    assert check(db, today=date(2026, 8, 18)) == 1
    assert [log.year_month for log in _logs(db)] == ["2026-07-20", "2026-08-20"]


def test_catches_up_when_the_job_was_late(setup):
    db, _, add = setup
    add(reminder_days_before=3)
    assert check(db, today=date(2026, 7, 19)) == 1
    assert "1일 뒤(7월 20일)" in _logs(db)[0].detail


def test_not_on_the_day_or_when_zero(setup):
    db, _, add = setup
    add(reminder_days_before=0)
    add(name="관리비", start=date(2026, 7, 21), reminder_days_before=3)
    assert check(db, today=date(2026, 7, 21)) == 0  # 그날은 자동으로 적히므로 알리지 않는다
    assert check(db, today=date(2026, 7, 17)) == 0


def test_uses_the_shifted_post_date(setup):
    db, _, add = setup
    recurring = add(start=date(2026, 8, 15), holiday_rule="next", reminder_days_before=2)  # 광복절(토)
    post = recurring.next_post_date
    assert post > date(2026, 8, 15)
    assert check(db, today=date(2026, 8, 13)) == 0  # 원래 날 이틀 전이 아니라
    assert check(db, today=post - timedelta(days=2)) == 1
    assert _logs(db)[0].year_month == post.isoformat()


def test_skipped_occurrence_is_not_reminded(setup):
    db, _, add = setup
    recurring = add(reminder_days_before=3)
    recurring_service.skip_next(db, recurring.id, date(2026, 7, 20))
    assert check(db, today=date(2026, 7, 17)) == 0


def test_wording_for_income_and_estimated(setup):
    db, _, add = setup
    add(name="월급", category="salary", type_="income", amount="3000000", reminder_days_before=3)
    add(name="관리비", amount="180000", amount_varies=True, account_id=None, reminder_days_before=3)
    assert check(db, today=date(2026, 7, 17)) == 2
    details = sorted(log.detail for log in _logs(db))
    assert details == [
        "관리비 약 180,000원이 3일 뒤(7월 20일) 나갈 예정이에요.",
        "월급 3,000,000원이 3일 뒤(7월 20일) 생활비 통장에 들어와요.",
    ]


def test_lead_is_capped(setup):
    db, _, add = setup
    add(start=date(2026, 9, 20), reminder_days_before=365)
    assert check(db, today=date(2026, 7, 17)) == 0
    assert check(db, today=date(2026, 9, 20) - timedelta(days=notification_reminder_service.RECURRING_REMINDER_MAX_DAYS)) == 1


def test_silent_when_turned_off(setup):
    db, user, add = setup
    add(reminder_days_before=3)
    notification_settings_service.set_prefs(db, {"recurring_reminder": False}, user.id)
    assert check(db, today=date(2026, 7, 17)) == 0


def test_sends_no_email(seeded_db, gmail_connected):
    db = seeded_db["db"]
    recurring_service.create_recurring(
        db, "월세", seeded_db["rent"].id, D("500000"), "monthly", date(2026, 7, 20), seeded_db["user"].id
    )
    with patch("app.services.notification_service.gmail_service.send_email") as send:
        assert check(db, today=date(2026, 7, 17)) == 1
    send.assert_not_called()
