"""대출 완납 알림 — 다 갚았는데 상환 반복거래가 켜져 있을 때 한 번."""

from datetime import date
from decimal import Decimal

from app.models.loan import Loan
from app.models.notification_log import NotificationLog
from app.services import loan_service, notification_reminder_service, recurring_service

D = Decimal


def _setup(seeded_db, balance: str):
    db = seeded_db["db"]
    loan = loan_service.create_loan(db, "신용대출", D(balance), D("0"), None, None, D("0"), None)
    recurring = recurring_service.create_recurring(
        db, name="대출 상환", category_id=seeded_db["rent"].id, amount=D("1000000"), frequency="monthly",
        start_date=date(2026, 11, 5), created_by=seeded_db["user"].id, loan_id=loan.id,
    )
    return db, loan, recurring


def test_alerts_once_when_repayments_clear_the_loan(seeded_db, gmail_disconnected):
    db, loan, _ = _setup(seeded_db, "1500000")
    check = notification_reminder_service.check_loan_paid_off

    recurring_service.generate_due_transactions(db, today=date(2026, 11, 5))
    assert check(db, today=date(2026, 11, 5)) == 0

    recurring_service.generate_due_transactions(db, today=date(2026, 12, 5))
    assert check(db, today=date(2026, 12, 5)) == 1
    log = db.query(NotificationLog).filter(NotificationLog.notif_type == "loan_paid_off").one()
    assert (log.year_month, log.related_id) == ("2026-12-05", loan.id)
    assert "'대출 상환'" in log.detail

    # 반복거래를 끄지 않아 한 번 더 생겨도 다시 알리지 않는다
    recurring_service.generate_due_transactions(db, today=date(2027, 1, 5))
    assert check(db, today=date(2027, 1, 5)) == 0

    # 잔액을 고쳐 다시 갚다가 0이 되면 또 알린다
    db.get(Loan, loan.id).balance = D("500000")
    db.commit()
    assert check(db, today=date(2027, 1, 6)) == 0
    recurring_service.generate_due_transactions(db, today=date(2027, 2, 5))
    assert check(db, today=date(2027, 2, 5)) == 1


def test_alerts_even_if_loan_was_deactivated_right_after_payoff(seeded_db, gmail_disconnected):
    db, loan, _ = _setup(seeded_db, "500000")
    recurring_service.generate_due_transactions(db, today=date(2026, 11, 5))
    loan_service.deactivate_loan(db, loan.id)
    assert notification_reminder_service.check_loan_paid_off(db, today=date(2026, 11, 5)) == 1


def test_silent_when_nothing_left_to_turn_off(seeded_db, gmail_disconnected):
    db, loan, recurring = _setup(seeded_db, "500000")
    recurring_service.generate_due_transactions(db, today=date(2026, 11, 5))
    recurring_service.deactivate_recurring(db, recurring.id)
    assert notification_reminder_service.check_loan_paid_off(db, today=date(2026, 11, 6)) == 0


def test_silent_for_loan_registered_with_zero_balance(seeded_db, gmail_disconnected):
    db, _, _ = _setup(seeded_db, "0")
    recurring_service.generate_due_transactions(db, today=date(2026, 11, 5))
    assert notification_reminder_service.check_loan_paid_off(db, today=date(2026, 11, 5)) == 0
