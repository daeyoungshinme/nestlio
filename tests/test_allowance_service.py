"""부부 각자의 월 용돈 예산(allowance_service) + 용돈 알림(notification_service.check_allowance_alert)."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.models.savings_product import SavingsProduct
from app.models.user import User
from app.models.user_setting import UserSetting
from app.services import allowance_service, notification_service
from tests.factories import make_transaction


def _spouse(db) -> User:
    spouse = User(id=uuid.uuid4(), email="spouse@example.com", display_name="지은")
    db.add(spouse)
    db.commit()
    return spouse


def test_allowances_default_to_zero_and_round_trip(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = _spouse(db)

    assert allowance_service.get_allowances(db) == {user.id: Decimal("0"), spouse.id: Decimal("0")}
    saved = allowance_service.set_allowances(db, {user.id: Decimal("300000")}, user.id)

    assert saved == {user.id: Decimal("300000"), spouse.id: Decimal("0")}
    assert allowance_service.month_status(db, "2026-08")[0]["user_id"] == user.id  # 0원인 사람은 빠진다
    assert len(allowance_service.month_status(db, "2026-08")) == 1


def test_set_allowances_rejects_non_member(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(allowance_service.AllowanceUserNotFoundError):
        allowance_service.set_allowances(db, {uuid.uuid4(): Decimal("1000")}, user.id)


def test_corrupted_allowance_falls_back_to_zero(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    for raw in ("NaN", "-5000", "abc"):
        db.query(UserSetting).delete()
        db.add(UserSetting(user_id=user.id, key=f"allowance:{user.id}", value=raw))
        db.commit()
        assert allowance_service.get_allowances(db)[user.id] == Decimal("0"), raw


def test_month_status_counts_only_own_variable_and_irregular_spending(seeded_db):
    """용돈 실적 = 그 사람이 쓴(owner) 변동·비정기 지출. 공통·배우자 몫·고정비·저축·다른 달은 빼고, 기록자는 상관없다."""
    db, user, food, rent, events = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"], seeded_db["events"]
    spouse = _spouse(db)
    savings_cat = Category(name="저축/투자", type="fixed", color="#10b981", sort_order=0, is_savings=True)
    product = SavingsProduct(name="ETF", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add_all([savings_cat, product])
    db.commit()
    allowance_service.set_allowances(db, {user.id: Decimal("84000")}, user.id)

    make_transaction(db, user, food, "30000", date(2026, 8, 3), owner_user_id=user.id)  # 변동 ✓
    make_transaction(db, spouse, events, "50000", date(2026, 8, 4), owner_user_id=user.id)  # 배우자가 대신 기록한 내 비정기 ✓
    make_transaction(db, user, rent, "700000", date(2026, 8, 1), owner_user_id=user.id)  # 고정비 ✗
    make_transaction(db, user, food, "20000", date(2026, 8, 5), owner_user_id=None)  # 공통 ✗
    make_transaction(db, user, food, "9000", date(2026, 8, 6), owner_user_id=spouse.id)  # 배우자 몫 ✗
    make_transaction(db, user, food, "8000", date(2026, 7, 31), owner_user_id=user.id)  # 다른 달 ✗
    make_transaction(db, user, savings_cat, "40000", date(2026, 8, 7), owner_user_id=user.id, savings_product_id=product.id)  # 저축 ✗

    [row] = allowance_service.month_status(db, "2026-08")

    assert row["spent"] == Decimal("80000")
    assert row["remaining"] == Decimal("4000")
    assert row["pct"] == pytest.approx(80000 / 84000 * 100)
    assert row["status"] == "warn"  # 가구 예산 경고 기준(기본 90%) 이상


def test_allowance_alert_logs_once_per_level_per_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id)

    make_transaction(db, user, food, "50000", date(2026, 8, 3), owner_user_id=user.id)
    assert notification_service.check_allowance_alert(db, user.id, "2026-08") is False  # 50%: 알림 없음

    make_transaction(db, user, food, "45000", date(2026, 8, 4), owner_user_id=user.id)
    assert notification_service.check_allowance_alert(db, user.id, "2026-08") is True  # 95%: 경고
    assert notification_service.check_allowance_alert(db, user.id, "2026-08") is False  # 같은 단계는 한 번

    make_transaction(db, user, food, "10000", date(2026, 8, 5), owner_user_id=user.id)
    assert notification_service.check_allowance_alert(db, user.id, "2026-08") is True  # 105%: 위험

    details = [log.detail for log in db.query(NotificationLog).filter(NotificationLog.notif_type == "allowance_alert").order_by(NotificationLog.id)]
    assert details[0] == "Spouse 1님 8월 용돈 95% 사용 (95,000원 / 100,000원)"
    assert len(details) == 2
    assert notification_service.check_allowance_alert(db, None, "2026-08") is False  # 공통 지출은 용돈이 아니다
