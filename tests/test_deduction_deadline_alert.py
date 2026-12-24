"""연말 공제 마감 알림 — 12월에 연금·청약 공제 한도가 남았으면 1일부터 한 번, 26일부터 한 번 더."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.services import (
    card_deduction_service,
    notification_reminder_service,
    notification_settings_service,
    savings_product_service,
)
from tests.factories import make_transaction, make_user

D = Decimal
check = notification_reminder_service.check_deduction_deadline
DEC_13 = date(2026, 12, 13)


def _product(db, owner, **kw):
    return savings_product_service.create_product(
        db, "상품", D("0"), D("0"), "savings", owner_user_id=owner and owner.id, **kw
    )


def _logs(db):
    return db.query(NotificationLog).filter(NotificationLog.notif_type == "deduction_deadline").order_by(NotificationLog.id).all()


def test_alerts_twice_in_december_only(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    card_deduction_service.set_profiles(db, [(me.id, D("50000000"), 0)], me.id)
    _product(db, me, pension_type="pension")

    assert check(db, today=date(2026, 11, 30)) is False
    assert check(db, today=DEC_13) is True
    assert check(db, today=date(2026, 12, 25)) is False
    assert check(db, today=date(2026, 12, 26)) is True
    assert check(db, today=date(2026, 12, 31)) is False
    assert check(db, today=date(2027, 1, 1)) is False

    logs = _logs(db)
    assert [log.year_month for log in logs] == ["2026:soon", "2026:last"]
    assert "18일 남았어요" in logs[0].detail
    assert "연금저축·IRP에 9,000,000원 더 넣으면 세금을 약 1,485,000원 더 돌려받아요" in logs[0].detail
    assert "연금저축은 6,000,000원까지, 나머지는 IRP예요" in logs[0].detail


def test_mail_carries_the_review_link(seeded_db, gmail_connected):
    db, me = seeded_db["db"], seeded_db["user"]
    _product(db, me, is_housing_subscription=True)
    with patch("app.services.gmail_service.send_email") as send:
        assert check(db, today=date(2026, 12, 31)) is True
    text = str(send.call_args)
    assert "마감이 오늘이에요" in text
    assert "청약저축에 3,000,000원 더 넣으면 소득공제가 1,200,000원 늘어요" in text
    assert "/review?tab=" in text


def test_skips_people_without_their_own_account_or_room(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    make_user(db, display_name="배우자")
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    db.add(category)
    db.commit()
    _product(db, None, pension_type="irp")  # 공통 소유는 누구 몫인지 몰라 알리지 않는다
    assert check(db, today=DEC_13) is False

    irp = _product(db, me, pension_type="irp")
    make_transaction(db, me, category, "8000000", date(2026, 5, 1), savings_product_id=irp.id)
    assert check(db, today=DEC_13) is True
    detail = _logs(db)[0].detail
    assert "배우자" not in detail
    assert "1,000,000원 더 넣으면 공제 한도를 다 채워요" in detail

    make_transaction(db, me, category, "1000000", date(2026, 12, 20), savings_product_id=irp.id)
    assert check(db, today=date(2026, 12, 26)) is False  # 다 채웠으면 마감 알림도 없다


def test_silent_when_inactive_over_salary_or_turned_off(seeded_db, gmail_disconnected):
    db, me = seeded_db["db"], seeded_db["user"]
    closed = _product(db, me, pension_type="pension")
    savings_product_service.deactivate_product(db, closed.id)
    _product(db, me, is_housing_subscription=True)
    card_deduction_service.set_profiles(db, [(me.id, D("80000000"), 0)], me.id)  # 7천만원 초과 — 청약 공제 없음
    assert check(db, today=DEC_13) is False

    _product(db, me, pension_type="pension")
    notification_settings_service.set_prefs(db, {"deduction_deadline": False}, me.id)
    assert check(db, today=DEC_13) is False
    notification_settings_service.set_prefs(db, {"deduction_deadline": True}, me.id)
    assert check(db, today=DEC_13) is True


def test_longest_detail_fits_the_inbox_column(seeded_db, gmail_disconnected):
    """두 사람 모두 연금·청약이 남은 가장 긴 문구도 500자 칸에서 잘리지 않는다(이름 10자 기준)."""
    db, me = seeded_db["db"], seeded_db["user"]
    me.display_name = "가" * 10
    db.commit()
    partner = make_user(db, display_name="나" * 10)
    card_deduction_service.set_profiles(db, [(u.id, D("50000000"), 0) for u in (me, partner)], me.id)
    for owner in (me, partner):
        _product(db, owner, pension_type="pension")
        _product(db, owner, is_housing_subscription=True)
    assert check(db, today=DEC_13) is True
    assert _logs(db)[0].detail.endswith("넣어 주세요.")
