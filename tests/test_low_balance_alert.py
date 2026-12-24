"""통장 잔액 부족 알림 — 통장마다 한 번, 알린 날이 지나기 전에는 다시 알리지 않는다."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.notification_log import NotificationLog
from app.services import (
    account_service,
    notification_reminder_service,
    notification_settings_service,
)
from tests.factories import make_transaction

D = Decimal
check = notification_reminder_service.check_low_balance


@pytest.fixture
def spend(seeded_db, gmail_disconnected):
    """생활비 통장(50만)에서 나갈 지출을 미리 적는 함수."""
    db = seeded_db["db"]
    account = account_service.create_account(db, name="생활비 통장", account_type="bank", initial_balance=D("500000"))

    def add(amount: str, on: date, description: str = "월세"):
        make_transaction(
            db, seeded_db["user"], seeded_db["rent"], amount, on, account_id=account.id, description=description
        )

    return db, seeded_db["user"], account, add


def _logs(db):
    return db.query(NotificationLog).filter(NotificationLog.notif_type == "low_balance").order_by(NotificationLog.id).all()


def test_alerts_once_until_the_warned_day_passes(spend):
    db, _, account, add = spend
    add("700000", date(2026, 7, 20))
    assert check(db, today=date(2026, 7, 12)) == 0
    assert check(db, today=date(2026, 7, 13)) == 1
    assert check(db, today=date(2026, 7, 14)) == 0

    # 더 일찍 나갈 돈이 생겨 예상 날짜가 당겨져도 또 울리지 않는다
    add("600000", date(2026, 7, 18), "병원비")
    assert check(db, today=date(2026, 7, 15)) == 0

    [log] = _logs(db)
    assert (log.year_month, log.related_type, log.related_id) == ("2026-07-20", "account", account.id)
    assert log.detail.startswith(
        "생활비 통장 잔액이 7월 20일에 200,000원 모자랄 수 있어요. 일주일 안에 나갈 돈이 700,000원(월세)인데 앱 잔액은 500,000원"
    )


def test_alerts_again_after_the_warned_day(spend):
    db, _, account, add = spend
    add("700000", date(2026, 7, 20))
    assert check(db, today=date(2026, 7, 14)) == 1

    account.initial_balance = D("1000000")  # 채워 넣어 넘겼다 → 잔액 30만
    db.commit()
    add("400000", date(2026, 8, 20))
    assert check(db, today=date(2026, 8, 14)) == 1
    assert [log.year_month for log in _logs(db)] == ["2026-07-20", "2026-08-20"]


def test_silent_when_turned_off(spend):
    db, user, _, add = spend
    add("700000", date(2026, 7, 20))
    notification_settings_service.set_prefs(db, {"low_balance": False}, user.id)
    assert check(db, today=date(2026, 7, 14)) == 0
