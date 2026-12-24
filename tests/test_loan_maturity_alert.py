"""대출 만기 알림 — 한꺼번에 갚거나 연장할 대출을 3개월 전과 1개월 전에 한 번씩."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.notification_log import NotificationLog
from app.services import (
    loan_service,
    notification_reminder_service,
    notification_settings_service,
)

D = Decimal
check = notification_reminder_service.check_loan_maturity


def _loan(db, method="bullet", balance="200000000", start="2025-03", term=24):
    return loan_service.create_loan(db, "전세대출", D(balance), D("0"), start, term, D("4"), method)


def test_alerts_three_months_and_one_month_before(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    loan = _loan(db)  # 만기 2027-03

    assert check(db, today=date(2026, 11, 30)) == 0
    assert check(db, today=date(2026, 12, 12)) == 1
    assert check(db, today=date(2027, 1, 31)) == 0
    assert check(db, today=date(2027, 2, 1)) == 1
    assert check(db, today=date(2027, 3, 31)) == 0
    assert check(db, today=date(2027, 4, 1)) == 0

    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "loan_maturity").order_by(NotificationLog.id)
    assert [(log.year_month, log.related_id) for log in logs] == [("2027-03:soon", loan.id), ("2027-03:near", loan.id)]
    assert "3개월 남았어요(2027년 3월)" in logs[0].detail

    # 2년 연장해 기간을 고치면 새 만기도 알린다
    loan.term_months = 48
    db.commit()
    assert check(db, today=date(2027, 4, 1)) == 0
    assert check(db, today=date(2028, 12, 1)) == 1


def test_first_seen_in_maturity_month(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    _loan(db, method=None)
    assert check(db, today=date(2027, 3, 5)) == 1
    log = db.query(NotificationLog).filter(NotificationLog.notif_type == "loan_maturity").one()
    assert log.detail.startswith("전세대출 만기가 이번 달이에요(2027년 3월)")


@pytest.mark.parametrize(
    "values",
    [
        {"method": "equal_payment"},
        {"method": "equal_principal"},
        {"method": "grace_period"},
        {"balance": "0"},
        {"start": None},
        {"term": None},
    ],
)
def test_silent_when_nothing_to_prepare(seeded_db, gmail_disconnected, values):
    db = seeded_db["db"]
    _loan(db, **values)
    assert check(db, today=date(2027, 2, 1)) == 0


def test_silent_when_inactive_or_turned_off(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    loan = _loan(db)
    notification_settings_service.set_prefs(db, {"loan_maturity": False}, seeded_db["user"].id)
    assert check(db, today=date(2027, 2, 1)) == 0
    notification_settings_service.set_prefs(db, {"loan_maturity": True}, seeded_db["user"].id)
    loan_service.deactivate_loan(db, loan.id)
    assert check(db, today=date(2027, 2, 1)) == 0
