from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.errors import PartialFailureError
from app.models.insurance_policy import InsurancePolicy
from app.models.notification_log import NotificationLog
from app.services import (
    account_service,
    notification_log_service,
    notification_reminder_service,
    notification_settings_service,
    settlement_service,
    transaction_service,
)
from tests.factories import make_transaction, make_user

_TODAY = date(2026, 7, 15)


def _couple_with_unsettled_july(seeded_db):
    """배우자를 더하고 7월 공통 지출 30,000원을 내 통장으로 낸다 → 배우자가 15,000원을 보내야 한다."""
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    mine = account_service.create_account(db, "내 통장", "bank", Decimal("0"), owner_user_id=me.id)
    make_transaction(db, me, seeded_db["food"], "30000", date(2026, 7, 10), account_id=mine.id)
    return db, me, spouse


def _plan_product(db, monthly="500000"):
    from app.models.category import Category
    from app.services import savings_product_service

    cat = Category(name="저축", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(cat)
    db.commit()
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal(monthly))
    return cat, product


def test_savings_pace_reminder_sends_once_near_month_end_when_plan_not_met(seeded_db, gmail_disconnected):
    from app.models.notification_log import NotificationLog

    db, user = seeded_db["db"], seeded_db["user"]
    cat, product = _plan_product(db)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=cat.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 9, 5), savings_product_id=product.id
    )

    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 20)) is False  # 아직 이르다
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is True
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 29)) is False  # 월 1회
    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "savings_pace_reminder").all()
    assert "300,000원이 남았어요" in log.detail


def test_savings_pace_reminder_skips_when_plan_already_met(seeded_db, gmail_disconnected):
    db, user = seeded_db["db"], seeded_db["user"]
    cat, product = _plan_product(db)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=cat.id, type_="expense", amount=Decimal("500000"), transaction_date=date(2026, 9, 5), savings_product_id=product.id
    )
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is False


def test_savings_pace_reminder_window_starts_three_days_before_month_end(seeded_db, gmail_disconnected):
    db = seeded_db["db"]
    _plan_product(db)
    # 9월 말일은 30일 — 27일은 3일 전이라 아직, 28일부터 창이 열린다.
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 27)) is False
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is True


def test_savings_pace_reminder_respects_disabled_pref(seeded_db, gmail_disconnected):
    from app.services import notification_settings_service

    db, user = seeded_db["db"], seeded_db["user"]
    _plan_product(db)
    notification_settings_service.set_prefs(db, {"savings_pace_reminder": False}, updated_by=user.id)
    assert notification_reminder_service.check_savings_pace_reminder(db, today=date(2026, 9, 28)) is False


def test_savings_pace_reminder_skips_without_any_plan(seeded_db, gmail_disconnected):
    assert notification_reminder_service.check_savings_pace_reminder(seeded_db["db"], today=date(2026, 9, 28)) is False


@patch("app.services.notification_service.gmail_service.send_email")
def test_settlement_reminder_from_the_3rd_once_for_last_month(mock_send, seeded_db, gmail_connected):
    db, _me, _spouse = _couple_with_unsettled_july(seeded_db)

    assert notification_reminder_service.check_settlement_reminder(db, today=date(2026, 8, 2)) is False  # 월간 메일이 먼저 알린다
    assert notification_reminder_service.check_settlement_reminder(db, today=date(2026, 8, 3)) is True
    assert notification_reminder_service.check_settlement_reminder(db, today=date(2026, 8, 4)) is False  # 달마다 한 번

    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "settlement_reminder").all()
    assert log.year_month == "2026-07" and "15,000원" in log.detail
    subject, body = mock_send.call_args.args[:2]
    assert "정산" in subject and "/transactions?settlement=2026-07" in body


def test_settlement_reminder_skips_settled_month_and_respects_toggle(seeded_db, gmail_disconnected):
    db, me, spouse = _couple_with_unsettled_july(seeded_db)
    notification_settings_service.set_prefs(db, {"settlement_reminder": False}, me.id)
    assert notification_reminder_service.check_settlement_reminder(db, today=date(2026, 8, 5)) is False

    notification_settings_service.set_prefs(db, {"settlement_reminder": True}, me.id)
    settlement_service.settle(
        db, "2026-07", settlement_service.Transfer(spouse.id, me.id, Decimal("15000")), user_id=me.id, now=datetime(2026, 8, 1, 9)
    )
    assert notification_reminder_service.check_settlement_reminder(db, today=date(2026, 8, 5)) is False
    assert db.query(NotificationLog).filter(NotificationLog.notif_type == "settlement_reminder").count() == 0


def _renewable(db, name, renewal_date, **kw):
    policy = InsurancePolicy(
        name=name,
        policy_type=kw.pop("policy_type", "diagnosis"),
        premium_amount=Decimal("30000"),
        is_renewable=kw.pop("is_renewable", True),
        next_renewal_date=renewal_date,
        **kw,
    )
    db.add(policy)
    db.commit()
    return policy


@patch("app.services.notification_service.gmail_service.send_email")
def test_insurance_renewal_alerts_once_per_renewal_date(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    policy = _renewable(db, "자동차보험", date(2026, 8, 14), policy_type="auto")

    assert notification_reminder_service.check_insurance_renewals(db, today=date(2026, 7, 14)) == 0  # 31일 전
    assert notification_reminder_service.check_insurance_renewals(db, today=_TODAY) == 1  # 30일 전
    assert notification_reminder_service.check_insurance_renewals(db, today=date(2026, 7, 16)) == 0  # 같은 갱신일은 한 번

    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "insurance_renewal").all()
    assert (log.year_month, log.related_type, log.related_id) == ("2026-08-14", "insurance_policy", policy.id)
    assert "30일 남았어요" in log.detail and "다이렉트" in log.detail
    subject, body = mock_send.call_args.args[:2]
    assert "자동차보험" in subject and "/review?tab=" in body

    policy.next_renewal_date = date(2027, 8, 14)
    db.commit()
    assert notification_reminder_service.check_insurance_renewals(db, today=date(2027, 8, 14)) == 1  # 다음 해 갱신일, 당일


def test_insurance_renewal_skips_irrelevant_policies_and_respects_toggle(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    soon = date(2026, 7, 20)
    _renewable(db, "비갱신", soon, is_renewable=False)
    _renewable(db, "해지", soon, is_active=False)
    _renewable(db, "지난 갱신일", date(2026, 7, 14))
    _renewable(db, "갱신일 없음", None)
    assert notification_reminder_service.check_insurance_renewals(db, today=_TODAY) == 0

    _renewable(db, "암보험", soon)
    notification_settings_service.set_prefs(db, {"insurance_renewal": False}, me.id)
    assert notification_reminder_service.check_insurance_renewals(db, today=_TODAY) == 0
    notification_settings_service.set_prefs(db, {"insurance_renewal": True}, me.id)
    assert notification_reminder_service.check_insurance_renewals(db, today=_TODAY) == 1


def test_insurance_renewal_failure_does_not_block_other_policies(seeded_db, gmail_disconnected, monkeypatch):
    db = seeded_db["db"]
    bad = _renewable(db, "가보험", date(2026, 7, 20))
    _renewable(db, "나보험", date(2026, 7, 20))
    bad_id, original = bad.id, notification_log_service.log_sent

    def flaky(db, notif_type, key, related_id, *args, **kw):
        if related_id == bad_id:
            raise RuntimeError("boom")
        original(db, notif_type, key, related_id, *args, **kw)

    monkeypatch.setattr(notification_log_service, "log_sent", flaky)
    with pytest.raises(PartialFailureError):
        notification_reminder_service.check_insurance_renewals(db, today=_TODAY)
    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "insurance_renewal").all()
    assert [log.detail.split()[0] for log in logs] == ["나보험"]
