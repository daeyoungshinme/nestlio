"""예적금 만기 — 이자 추정, 남은 납입, 만기 뒤 월 계획, 두 단계 알림."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.notification_log import NotificationLog
from app.services import (
    notification_reminder_service,
    notification_settings_service,
    savings_maturity_service,
    savings_product_plan_service,
    savings_product_service,
)
from tests.factories import make_transaction

D = Decimal
OPENED = date(2026, 3, 15)
MATURITY = date(2027, 3, 15)


def _product(db, name="적금", balance="0", monthly="0", product_type="savings", **maturity):
    values = {"opened_on": OPENED, "maturity_date": MATURITY, "interest_rate": D("4"), "deposit_kind": "installment"}
    return savings_product_service.create_product(
        db, name, D(balance), D(monthly), product_type, maturity={**values, **maturity}
    )


@pytest.mark.parametrize(
    "kind,principal,rate,months,interest,after_tax",
    [
        # 예금 1,000만원 연 4% 12개월 → 400,000원, 세금 61,600원
        ("lump", "10000000", "4", 12, "400000", "338400"),
        ("lump", "10000000", "3.5", 6, "175000", "148050"),
        # 적금 월 100만원 12개월 연 4% → 1,000,000 × 4% / 12 × 78 = 260,000원, 세금 40,040원
        ("installment", "12000000", "4", 12, "260000", "219960"),
        ("lump", "10000000", "0", 12, "0", "0"),
    ],
)
def test_estimate_simple_interest(kind, principal, rate, months, interest, after_tax):
    result = savings_maturity_service.estimate(kind, D(principal), D(rate), months)
    assert (result.interest, result.interest_after_tax) == (D(interest), D(after_tax))
    assert result.total_after_tax == D(principal) + D(after_tax)


def test_installment_principal_adds_deposits_still_to_come(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    seeded_db["food"].is_savings = True  # 저축 상품은 저축 카테고리에만 연결된다
    product = _product(db, balance="9000000", monthly="1000000")
    today = date(2026, 12, 12)

    # 12·1·2월 세 번 남음(만기 달 3월은 납입 없음)
    [row] = savings_maturity_service.list_maturities(db, today)
    assert row["days_left"] == 93
    assert row["estimate"].principal == D("12000000")

    # 이번 달 몫을 넣으면 잔액으로 옮겨 갈 뿐 만기 원금은 같다
    make_transaction(db, me, seeded_db["food"], "1000000", today, savings_product_id=product.id)
    db.refresh(product)
    savings_product_service.adjust_balance(db, product.id, D("10000000") - product.current_balance)
    db.commit()
    [row] = savings_maturity_service.list_maturities(db, today)
    assert row["estimate"].principal == D("12000000")


def test_lump_deposit_ignores_monthly_plan_and_missing_fields_have_no_estimate(seeded_db):
    db = seeded_db["db"]
    _product(db, "예금", "10000000", "500000", deposit_kind="lump")
    _product(db, "이율 없음", "10000000", interest_rate=None, maturity_date=date(2027, 4, 1))
    _product(db, "만기 없음", maturity_date=None)
    rows = savings_maturity_service.list_maturities(db, date(2026, 12, 12))
    assert [r["name"] for r in rows] == ["예금", "이율 없음"]
    assert rows[0]["estimate"].total_after_tax == D("10338400")
    assert rows[1]["estimate"] is None


def test_maturity_fields_are_kept_only_for_savings_type(seeded_db):
    db = seeded_db["db"]
    product = _product(db)
    assert product.maturity_date == MATURITY
    updated = savings_product_service.update_product(
        db, product.id, "투자", None, D("0"), "investment", maturity={"maturity_date": MATURITY}
    )
    assert (updated.opened_on, updated.maturity_date, updated.interest_rate, updated.deposit_kind) == (None,) * 4


def test_monthly_plan_stops_at_maturity_month_but_explicit_targets_stay(seeded_db):
    db = seeded_db["db"]
    product = _product(db, monthly="300000")

    def planned(ym):
        return savings_product_plan_service.planned_by_product_for_month(db, ym)[product.id]

    assert planned("2027-02") == D("300000")
    assert planned("2027-03") == planned("2028-01") == 0
    default = savings_product_plan_service.get_annual_plan(db, product.id, 2027)["monthly_targets"]
    assert [t["target_amount"] for t in default[:4]] == [D("300000"), D("300000"), 0, 0]

    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2027, "2027-01", "2027-12", [{"year_month": "2027-05", "target_amount": D("70000")}]
    )
    assert planned("2027-05") == D("70000")  # 직접 정한 값
    assert planned("2027-06") == 0  # 값이 빠진 달


@patch("app.services.notification_service.gmail_service.send_email")
def test_maturity_alerts_twice_then_again_for_new_maturity(mock_send, seeded_db, gmail_connected):
    db = seeded_db["db"]
    product = _product(db, "예금", "10000000", deposit_kind="lump")
    check = notification_reminder_service.check_savings_maturity

    assert check(db, today=date(2027, 2, 12)) == 0  # 31일 전
    assert check(db, today=date(2027, 2, 13)) == 1  # 30일 전
    assert check(db, today=date(2027, 3, 14)) == 0
    assert check(db, today=date(2027, 3, 17)) == 1  # 만기일에 잡이 못 돌아도 따라잡는다
    assert check(db, today=date(2027, 3, 18)) == 0

    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "savings_maturity").order_by(NotificationLog.id)
    assert [(log.year_month, log.related_type, log.related_id) for log in logs] == [
        ("2027-03-15:soon", "savings_product", product.id),
        ("2027-03-15:due", "savings_product", product.id),
    ]
    assert "30일 남았어요" in logs[0].detail and "10,338,400원" in logs[0].detail
    assert "만기가 됐어요" in logs[1].detail
    assert "/accounts?section=" in mock_send.call_args.args[1]

    product.maturity_date = date(2028, 3, 15)
    db.commit()
    assert check(db, today=date(2028, 3, 1)) == 1


def test_maturity_alert_skips_long_past_dates_and_respects_toggle(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    _product(db)
    assert notification_reminder_service.check_savings_maturity(db, today=date(2027, 3, 23)) == 0
    notification_settings_service.set_prefs(db, {"savings_maturity": False}, me.id)
    assert notification_reminder_service.check_savings_maturity(db, today=date(2027, 3, 15)) == 0
