"""big_expense_service — 평소보다 큰 지출을 배우자 알림함에 남기는 판정."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import partial
from unittest.mock import patch

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.models.notification_read import NotificationRead
from app.services import (
    big_expense_service,
    coaching_settings_service,
    notification_settings_service,
    transaction_refund_service,
)
from tests.factories import make_transaction, make_user

TODAY = date(2026, 8, 20)
NOW = datetime(2026, 8, 20, 12, 0)
make_partner = partial(make_user, email="spouse2@example.com", display_name="Spouse 2")
DEFAULTS = {"big_expense_multiplier": 3, "big_expense_min_amount": 100_000, "big_expense_no_history_amount": 500_000}


def _history(db, user, category, amounts, start=date(2026, 7, 1)):
    for i, amount in enumerate(amounts):
        make_transaction(db, user, category, str(amount), start + timedelta(days=i))


def _check(db, user, tx):
    return big_expense_service.check(db, user, tx, today=TODAY, now=NOW)


# --- 순수 판정 -------------------------------------------------------------------------------------------


def test_judge_uses_median_times_multiplier_and_min_amount():
    history = [Decimal(v) for v in (40_000, 50_000, 50_000, 60_000, 1_000_000)]  # 중앙값 50,000(튀는 값에 안 끌림)

    assert big_expense_service.judge(Decimal("150000"), history, DEFAULTS).median == Decimal("50000")
    assert big_expense_service.judge(Decimal("149999"), history, DEFAULTS) is None
    small = [Decimal(v) for v in (5_000,) * 5]
    # 15,000원은 평소의 3배지만 최소 금액(10만원)을 못 넘는다
    assert big_expense_service.judge(Decimal("15000"), small, DEFAULTS) is None
    assert big_expense_service.judge(Decimal("100000"), small, DEFAULTS).median == Decimal("5000")


def test_judge_with_few_history_uses_absolute_amount_only():
    history = [Decimal("10000")] * 4  # 5건 미만

    assert big_expense_service.judge(Decimal("499999"), history, DEFAULTS) is None
    assert big_expense_service.judge(Decimal("500000"), history, DEFAULTS).median is None
    assert big_expense_service.judge(Decimal("900000"), history, {**DEFAULTS, "big_expense_no_history_amount": 0}) is None


# --- check -----------------------------------------------------------------------------------------------


def test_check_logs_for_partner_and_marks_actor_read(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    partner = make_partner(db)
    _history(db, user, food, [30_000, 40_000, 40_000, 50_000, 60_000])
    tx = make_transaction(db, user, food, "200000", TODAY, description="한우 오마카세")

    log_id = _check(db, user, tx)

    log = db.get(NotificationLog, log_id)
    assert (log.notif_type, log.related_type, log.related_id) == ("big_expense", "transaction", tx.id)
    assert log.detail == (
        "Spouse 1님이 평소보다 큰 지출을 적었어요: 8/20 한우 오마카세 200,000원\n식비에는 보통 한 번에 40,000원쯤 써요"
    )
    readers = {r.user_id for r in db.query(NotificationRead).filter_by(notification_log_id=log_id)}
    assert readers == {user.id}  # 배우자에게는 안 읽은 알림
    assert partner.id not in readers


def test_check_without_history_uses_absolute_amount(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    make_partner(db)
    tx = make_transaction(db, user, events, "500000", TODAY)

    log_id = _check(db, user, tx)

    assert db.get(NotificationLog, log_id).detail == "Spouse 1님이 큰 지출을 적었어요: 8/20 경조사비 500,000원"
    assert _check(db, user, make_transaction(db, user, events, "499000", TODAY)) is None


def test_check_skips_ordinary_amounts_and_old_history(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_partner(db)
    # 7개월 전 기록은 견주지 않는다 — 남은 건 4건이라 절대 금액(50만원)으로 본다
    _history(db, user, food, [10_000] * 3, start=date(2026, 1, 1))
    _history(db, user, food, [10_000] * 4)

    assert _check(db, user, make_transaction(db, user, food, "200000", TODAY)) is None


def test_check_skips_savings_imports_recurring_and_old_dates(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_partner(db)
    savings = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    db.add(savings)
    db.commit()

    imported = make_transaction(db, user, food, "900000", TODAY)
    imported.source = "import"
    recurring = make_transaction(db, user, food, "900000", TODAY)
    recurring.source = "recurring"
    db.commit()

    assert _check(db, user, make_transaction(db, user, savings, "900000", TODAY)) is None
    original = make_transaction(db, user, food, "900000", TODAY - timedelta(days=30))
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("900000"), transaction_date=TODAY
    )
    assert _check(db, user, refund) is None
    assert _check(db, user, imported) is None
    assert _check(db, user, recurring) is None
    assert _check(db, user, make_transaction(db, user, food, "900000", TODAY - timedelta(days=8))) is None
    assert _check(db, user, make_transaction(db, user, food, "900000", TODAY - timedelta(days=7))) is not None


def test_check_needs_partner_and_toggle(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]

    assert _check(db, user, make_transaction(db, user, food, "900000", TODAY)) is None  # 혼자 쓰는 가구
    make_partner(db)
    notification_settings_service.set_prefs(db, {"big_expense": False}, user.id)
    assert _check(db, user, make_transaction(db, user, food, "900000", TODAY)) is None


def test_check_uses_household_thresholds(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_partner(db)
    coaching_settings_service.set_thresholds(db, {"big_expense_no_history_amount": 300_000}, user.id)

    assert coaching_settings_service.get_thresholds(db)["big_expense_no_history_amount"] == 300_000
    assert _check(db, user, make_transaction(db, user, food, "300000", TODAY)) is not None


def test_check_best_effort_swallows_errors(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "900000", TODAY)

    with patch.object(big_expense_service, "check", side_effect=RuntimeError("down")):
        big_expense_service.check_best_effort(db, user, tx)  # 예외가 올라오지 않는다
