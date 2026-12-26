"""부부 각자의 월 용돈 예산(allowance_service) + 용돈 알림(notification_service.check_allowance_alert)."""

import json
import uuid
from datetime import date
from decimal import Decimal
from functools import partial

import pytest

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.models.savings_product import SavingsProduct
from app.models.user_setting import UserSetting
from app.services import allowance_service, notification_service
from tests.factories import make_transaction, make_user

_spouse = partial(make_user, email="spouse@example.com", display_name="지은")


def test_allowances_default_to_zero_and_round_trip(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = _spouse(db)

    assert allowance_service.get_allowances(db) == {user.id: Decimal("0"), spouse.id: Decimal("0")}
    saved = allowance_service.set_allowances(db, {user.id: Decimal("300000")}, user.id, today=date(2026, 1, 1))

    assert saved == {user.id: Decimal("300000"), spouse.id: Decimal("0")}
    assert allowance_service.month_status(db, "2026-08")[0]["user_id"] == user.id  # 0원인 사람은 빠진다
    assert len(allowance_service.month_status(db, "2026-08")) == 1


def test_set_allowances_rejects_non_member(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(allowance_service.AllowanceUserNotFoundError):
        allowance_service.set_allowances(db, {uuid.uuid4(): Decimal("1000")}, user.id, today=date(2026, 1, 1))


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
    allowance_service.set_allowances(db, {user.id: Decimal("84000")}, user.id, today=date(2026, 1, 1))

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


def _status(db, user_id, year_month):
    return next(r for r in allowance_service.month_status(db, year_month) if r["user_id"] == user_id)


def test_rollover_adds_last_months_leftover_and_subtracts_overspend(seeded_db):
    """이월을 켠 사람은 이번 달 용돈 = 정한 용돈 + (지난달 용돈 − 지난달 쓴 돈). 끈 사람은 그대로(carried null)."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = _spouse(db)
    allowance_service.set_allowances(
        db, {user.id: Decimal("300000"), spouse.id: Decimal("200000")}, user.id, rollovers={user.id: True}
    , today=date(2026, 1, 1))
    make_transaction(db, user, food, "250000", date(2026, 7, 10), owner_user_id=user.id)  # 지난달 5만원 남김
    make_transaction(db, spouse, food, "260000", date(2026, 7, 10), owner_user_id=spouse.id)  # 이월 끔 — 영향 없음
    make_transaction(db, user, food, "100000", date(2026, 8, 2), owner_user_id=user.id)

    mine = _status(db, user.id, "2026-08")
    assert (mine["base_allowance"], mine["carried"], mine["allowance"]) == (Decimal("300000"), Decimal("50000"), Decimal("350000"))
    assert (mine["spent"], mine["remaining"]) == (Decimal("100000"), Decimal("250000"))
    theirs = _status(db, spouse.id, "2026-08")
    assert (theirs["carried"], theirs["allowance"]) == (None, Decimal("200000"))

    # 지난달에 넘쳤으면 모자란 만큼 뺀다 — 9월은 8월 10만원 쓴 걸로 +20만원, 한 달 치만(7월 몫은 넘어오지 않는다)
    assert _status(db, user.id, "2026-09")["carried"] == Decimal("200000")
    make_transaction(db, user, food, "400000", date(2026, 8, 20), owner_user_id=user.id)
    sept = _status(db, user.id, "2026-09")
    assert (sept["carried"], sept["allowance"]) == (Decimal("-200000"), Decimal("100000"))


def test_rollover_never_goes_below_zero_and_crosses_year(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id, rollovers={user.id: True}, today=date(2026, 1, 1))
    make_transaction(db, user, food, "350000", date(2026, 12, 15), owner_user_id=user.id)
    make_transaction(db, user, food, "10000", date(2027, 1, 3), owner_user_id=user.id)

    jan = _status(db, user.id, "2027-01")
    assert (jan["carried"], jan["allowance"], jan["remaining"]) == (Decimal("-250000"), Decimal("0"), Decimal("-10000"))
    # 용돈이 0원인 달에 쓰면 넘친 것
    assert (jan["pct"], jan["status"]) == (100.0, "critical")


def test_rollover_flag_round_trip_and_corrupted_value(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    assert allowance_service.get_rollovers(db) == {user.id: False}
    allowance_service.set_allowances(db, {}, user.id, rollovers={user.id: True}, today=date(2026, 1, 1))
    assert allowance_service.get_rollovers(db) == {user.id: True}
    assert allowance_service.list_allowances(db)[0]["rollover"] is True
    db.query(UserSetting).filter(UserSetting.key == f"allowance_rollover:{user.id}").update({"value": "yes"})
    db.commit()
    assert allowance_service.get_rollovers(db) == {user.id: False}
    with pytest.raises(allowance_service.AllowanceUserNotFoundError):
        allowance_service.set_allowances(db, {}, user.id, rollovers={uuid.uuid4(): True}, today=date(2026, 1, 1))


def test_allowance_alert_logs_once_per_level_per_month(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id, today=date(2026, 1, 1))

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


def test_changed_amount_applies_from_that_month_and_keeps_earlier_months(seeded_db):
    """금액을 바꾸면 그 달부터 — 지난달 몫·이월은 그때 금액 그대로(처음 기록이 생길 때 바꾸기 전 금액을 "*"로 남긴다)."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    allowance_service.set_allowances(db, {user.id: Decimal("300000")}, user.id, rollovers={user.id: True}, today=date(2026, 1, 1))
    # 기록이 있는 채로 8월에 40만원으로 올린다
    allowance_service.set_allowances(db, {user.id: Decimal("400000")}, user.id, today=date(2026, 8, 20))
    make_transaction(db, user, food, "250000", date(2026, 7, 10), owner_user_id=user.id)

    july = _status(db, user.id, "2026-07")
    assert july["base_allowance"] == Decimal("300000")
    aug = _status(db, user.id, "2026-08")
    # 8월 용돈은 새 금액, 이월은 7월 용돈(30만) − 7월 쓴 돈(25만)
    assert (aug["base_allowance"], aug["carried"], aug["allowance"]) == (Decimal("400000"), Decimal("50000"), Decimal("450000"))
    assert allowance_service.list_allowances(db)[0]["amount"] == Decimal("400000")


def test_first_change_keeps_the_old_amount_for_past_months(seeded_db):
    """이 기능 전에 정한 금액(기록 없음)을 처음 바꾸면 그 전 달들은 옛 금액으로 남는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    db.add(UserSetting(user_id=user.id, key=f"allowance:{user.id}", value="200000"))
    db.commit()
    assert _status(db, user.id, "2026-03")["base_allowance"] == Decimal("200000")  # 기록 없음 — 모든 달이 지금 금액

    allowance_service.set_allowances(db, {user.id: Decimal("250000")}, user.id, today=date(2026, 9, 2))
    assert _status(db, user.id, "2026-03")["base_allowance"] == Decimal("200000")
    assert _status(db, user.id, "2026-08")["base_allowance"] == Decimal("200000")
    assert _status(db, user.id, "2026-09")["base_allowance"] == Decimal("250000")
    assert _status(db, user.id, "2027-01")["base_allowance"] == Decimal("250000")


def test_saving_the_same_amount_does_not_write_history(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id, today=date(2026, 1, 1))
    allowance_service.set_allowances(db, {user.id: Decimal("100000")}, user.id, today=date(2026, 6, 1))
    row = db.query(UserSetting).filter(UserSetting.key == f"allowance_history:{user.id}").one()
    assert json.loads(row.value) == {"*": "0", "2026-01": "100000"}


def test_first_month_with_allowance_carries_nothing(seeded_db):
    """처음 정한 달은 지난달 용돈이 없었으므로(0원) 이월을 켰어도 넘길 게 없다 — 지난달 지출을 빼지 않는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "90000", date(2026, 7, 10), owner_user_id=user.id)
    allowance_service.set_allowances(db, {user.id: Decimal("300000")}, user.id, rollovers={user.id: True}, today=date(2026, 8, 1))
    aug = _status(db, user.id, "2026-08")
    assert (aug["carried"], aug["allowance"]) == (None, Decimal("300000"))
    assert allowance_service.month_status(db, "2026-07") == []  # 정하기 전 달엔 용돈이 없었다


@pytest.mark.parametrize("raw", ["not json", "[1, 2]", '{"2026-13": "1000"}', '{"2026-08": "-5"}'])
def test_corrupted_history_falls_back_to_current_amount(seeded_db, raw):
    db, user = seeded_db["db"], seeded_db["user"]
    db.add_all(
        [
            UserSetting(user_id=user.id, key=f"allowance:{user.id}", value="150000"),
            UserSetting(user_id=user.id, key=f"allowance_history:{user.id}", value=raw),
        ]
    )
    db.commit()
    assert _status(db, user.id, "2026-08")["base_allowance"] == Decimal("150000")


def test_account_structure_uses_that_months_allowance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    allowance_service.set_allowances(db, {user.id: Decimal("300000")}, user.id, today=date(2026, 1, 1))
    allowance_service.set_allowances(db, {user.id: Decimal("500000")}, user.id, today=date(2026, 9, 1))
    assert allowance_service.allowances_for_month(db, "2026-08")[user.id] == Decimal("300000")
    assert allowance_service.allowances_for_month(db, "2026-09")[user.id] == Decimal("500000")
