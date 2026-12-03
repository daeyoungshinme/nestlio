"""notification_inbox_service — 목표 응원(send_goal_cheer)의 저장 형태."""

from datetime import date, datetime
from functools import partial
from unittest.mock import patch

import pytest

from app.models.notification_log import NotificationLog
from app.models.notification_reaction import NotificationReaction
from app.services import notification_inbox_service
from tests.factories import make_user


def test_send_goal_cheer_key_fits_column_even_with_microseconds(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    now = datetime(2026, 9, 26, 14, 32, 26, 123456)

    log_id = notification_inbox_service.send_goal_cheer(
        db, user.id, "Spouse 1", goal_id=7, goal_name="내집마련", emoji="💪", message=None, now=now
    )

    log = db.get(NotificationLog, log_id)
    # String(20) 컬럼 — 마이크로초까지 붙이면 26자라 Postgres가 거부한다.
    assert log.year_month == "2026-09-26T14:32:26"
    assert (log.notif_type, log.related_type, log.related_id) == ("goal_cheer", "goal", 7)


def test_send_goal_cheer_trims_message_and_treats_blank_as_none(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    long_id = notification_inbox_service.send_goal_cheer(
        db, user.id, "Spouse 1", goal_id=7, goal_name="내집마련", emoji="🎉", message="  " + "가" * 300 + "  "
    )
    blank_id = notification_inbox_service.send_goal_cheer(
        db, user.id, "Spouse 1", goal_id=7, goal_name="내집마련", emoji="🎉", message="   "
    )

    reactions = {r.notification_log_id: r for r in db.query(NotificationReaction).all()}
    assert reactions[long_id].message == "가" * 200
    assert reactions[blank_id].message is None
    assert db.get(NotificationLog, blank_id).detail == 'Spouse 1님이 "내집마련" 목표에 🎉 응원을 보냈어요'


def test_send_goal_cheer_rejects_unknown_emoji(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(notification_inbox_service.InvalidReactionError):
        notification_inbox_service.send_goal_cheer(
            db, user.id, "Spouse 1", goal_id=7, goal_name="내집마련", emoji="🙂", message=None
        )


# --- 배우자 저축 알림(partner_saving) ---------------------------------------------------------------


def _savings_tx(db, user, food, savings_product_id=None):
    from decimal import Decimal

    from app.models.savings_product import SavingsProduct
    from app.models.transaction import Transaction

    if savings_product_id is None:
        product = SavingsProduct(name="ETF", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
        db.add(product)
        db.flush()
        savings_product_id = product.id
    tx = Transaction(
        user_id=user.id,
        category_id=food.id,
        type="expense",
        amount=Decimal("300000"),
        transaction_date=datetime(2026, 10, 8).date(),
        savings_product_id=savings_product_id,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def test_log_partner_saving_records_inbox_entry_read_by_actor(seeded_db):
    from app.models.notification_read import NotificationRead

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = _savings_tx(db, user, food)

    log_id = notification_inbox_service.log_partner_saving(db, user.id, "Spouse 1", tx, now=datetime(2026, 10, 8, 9, 0))

    log = db.get(NotificationLog, log_id)
    assert (log.notif_type, log.related_type, log.related_id) == ("partner_saving", "savings_product", tx.savings_product_id)
    assert log.detail == 'Spouse 1님이 "ETF"에 300,000원 저축했어요'
    assert db.query(NotificationRead).filter_by(notification_log_id=log_id, user_id=user.id).count() == 1


def test_log_partner_saving_failure_rolls_back_so_session_stays_usable(seeded_db):
    """거래 저장 라우터는 이 실패를 로그로만 흡수하고 같은 세션으로 응답을 만든다 — 롤백은 서비스가 맡는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = _savings_tx(db, user, food)

    with patch.object(db, "flush", side_effect=RuntimeError("db hiccup")):
        with pytest.raises(RuntimeError):
            notification_inbox_service.log_partner_saving(db, user.id, "Spouse 1", tx)

    assert db.query(NotificationLog).filter_by(notif_type="partner_saving").count() == 0
    assert tx.amount is not None  # 세션이 쓸 수 있는 상태(응답 직렬화 가능)


def test_log_partner_saving_skips_non_savings_and_disabled(seeded_db):
    from decimal import Decimal

    from app.models.transaction import Transaction
    from app.services import notification_settings_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    plain = Transaction(
        user_id=user.id, category_id=food.id, type="expense", amount=Decimal("1000"), transaction_date=datetime(2026, 10, 8).date()
    )
    db.add(plain)
    db.commit()
    assert notification_inbox_service.log_partner_saving(db, user.id, "Spouse 1", plain) is None

    notification_settings_service.set_prefs(db, {"partner_saving": False}, user.id)
    tx = _savings_tx(db, user, food)
    assert notification_inbox_service.log_partner_saving(db, user.id, "Spouse 1", tx) is None
    assert db.query(NotificationLog).filter_by(notif_type="partner_saving").count() == 0


def test_partner_saving_accepts_reactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = _savings_tx(db, user, food)
    log_id = notification_inbox_service.log_partner_saving(db, user.id, "Spouse 1", tx)

    notification_inbox_service.add_reaction(db, user.id, log_id, "👏", "멋져!")

    reaction = db.query(NotificationReaction).filter_by(notification_log_id=log_id).one()
    assert (reaction.emoji, reaction.message) == ("👏", "멋져!")


def _first_returns_none_once():
    """두 요청이 동시에 "아직 없음"을 본 상황 — 첫 조회만 None을 돌려 다른 요청이 먼저 기록한 행을 못 본 것처럼 만든다."""
    from sqlalchemy.orm import Query

    original = Query.first
    calls = {"n": 0}

    def fake(self):
        calls["n"] += 1
        return None if calls["n"] == 1 else original(self)

    return patch.object(Query, "first", fake)


def test_mark_read_double_tap_is_idempotent(seeded_db):
    """더블 탭으로 같은 읽음 요청이 겹치면 유니크 제약에 걸려 500이었다 — 이미 읽음이니 성공으로 본다."""
    from app.models.notification_read import NotificationRead
    from app.services import notification_log_service

    db, user = seeded_db["db"], seeded_db["user"]
    notification_log_service.log_sent(db, "email_weekly", "2026-07-27")
    log_id = db.query(NotificationLog).one().id
    notification_inbox_service.mark_read(db, user.id, log_id)

    with _first_returns_none_once():
        notification_inbox_service.mark_read(db, user.id, log_id)

    assert db.query(NotificationRead).count() == 1


def test_add_reaction_double_tap_updates_the_winning_row(seeded_db):
    from app.services import notification_log_service

    db, user = seeded_db["db"], seeded_db["user"]
    notification_log_service.log_sent(db, "goal_milestone", "25", related_id=1, related_type="goal")
    log_id = db.query(NotificationLog).one().id
    notification_inbox_service.add_reaction(db, user.id, log_id, "🎉")

    with _first_returns_none_once():
        notification_inbox_service.add_reaction(db, user.id, log_id, "👏", "최고")

    reaction = db.query(NotificationReaction).one()
    assert (reaction.emoji, reaction.message) == ("👏", "최고")


# --- 배우자 지출 하루 요약(partner_daily_spending) ------------------------------------------------


def _expense(db, recorder, category, amount, *, created_at, owner=None, **extra):
    from decimal import Decimal

    from app.models.transaction import Transaction

    tx = Transaction(
        user_id=recorder.id,
        owner_user_id=owner,
        category_id=category.id,
        type="expense",
        amount=Decimal(amount),
        transaction_date=created_at.date(),
        description=extra.pop("description", None),
        created_at=created_at,
        **extra,
    )
    db.add(tx)
    db.commit()
    return tx


_spouse = partial(make_user, email="spouse@example.com", display_name="지은")


_DAY = datetime(2026, 10, 8, 12, 0)
_NOW = datetime(2026, 10, 8, 20, 0)


def test_partner_daily_spending_summarizes_each_recorder_and_marks_own_read(seeded_db):
    from app.models.notification_read import NotificationRead

    db, food, rent = seeded_db["db"], seeded_db["food"], seeded_db["rent"]
    spouse = _spouse(db)
    _expense(db, spouse, food, "12000", created_at=_DAY, owner=spouse.id, description="점심")
    _expense(db, spouse, rent, "40000", created_at=_DAY, owner=None, description="장보기")

    assert notification_inbox_service.log_partner_daily_spending(db, today=_DAY.date(), now=_NOW) == 1

    log = db.query(NotificationLog).filter(NotificationLog.notif_type == "partner_daily_spending").one()
    assert log.detail == "하루 동안 지은님이 지출 2건, 52,000원을 기록했어요 (공통 1건)\n가장 큰 지출: 장보기 40,000원"
    assert log.year_month == f"2026-10-08:{spouse.id.hex[:8]}"
    readers = {r.user_id for r in db.query(NotificationRead).filter(NotificationRead.notification_log_id == log.id)}
    assert readers == {spouse.id}  # 기록한 본인은 읽음, 배우자(user)에겐 안 읽음
    # 재실행해도 하루 한 번
    assert notification_inbox_service.log_partner_daily_spending(db, today=_DAY.date(), now=_NOW) == 0


def test_partner_daily_spending_skips_recurring_savings_other_days_and_solo_household(seeded_db):
    from datetime import timedelta
    from decimal import Decimal

    from app.models.recurring_expense import RecurringExpense
    from app.models.savings_product import SavingsProduct

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    # 혼자면 알릴 상대가 없다
    _expense(db, user, food, "1000", created_at=_DAY)
    assert notification_inbox_service.log_partner_daily_spending(db, today=_DAY.date(), now=_NOW) == 0

    spouse = _spouse(db)
    product = SavingsProduct(name="ETF", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add(product)
    db.flush()
    recurring = RecurringExpense(
        name="구독", category_id=food.id, type="expense", amount=Decimal("9900"), frequency="monthly",
        start_date=_DAY.date(), next_due_date=_DAY.date(), created_by=spouse.id,
    )
    db.add(recurring)
    db.commit()
    _expense(db, spouse, food, "9900", created_at=_DAY, recurring_expense_id=recurring.id, source="recurring")  # 반복 자동 생성
    _expense(db, spouse, food, "70000", created_at=_DAY, source="import")  # CSV 가져오기
    _expense(db, spouse, food, "300000", created_at=_DAY, savings_product_id=product.id)  # 저축
    _expense(db, spouse, food, "5000", created_at=_DAY - timedelta(days=1))  # 어제 기록

    notification_inbox_service.log_partner_daily_spending(db, today=_DAY.date(), now=_NOW)

    details = [log.detail for log in db.query(NotificationLog).filter(NotificationLog.notif_type == "partner_daily_spending")]
    assert details == ["하루 동안 Spouse 1님이 지출 1건, 1,000원을 기록했어요 (공통 1건)\n가장 큰 지출: 식비 1,000원"]


def test_partner_daily_spending_window_runs_from_last_evening_to_this_evening(seeded_db):
    """20:00 경계로 자른다 — 어제 20시 이후 기록은 오늘 요약에, 오늘 20시 이후 기록은 내일 요약에 들어간다."""
    db, food = seeded_db["db"], seeded_db["food"]
    spouse = _spouse(db)
    _expense(db, spouse, food, "1000", created_at=datetime(2026, 10, 7, 20, 0))  # 어제 요약 경계 — 어제 몫
    _expense(db, spouse, food, "2000", created_at=datetime(2026, 10, 7, 21, 30))  # 어제 밤
    _expense(db, spouse, food, "3000", created_at=datetime(2026, 10, 8, 20, 0))  # 오늘 경계 — 오늘 몫
    _expense(db, spouse, food, "4000", created_at=datetime(2026, 10, 8, 20, 10))  # 잡 지연 중 기록 — 내일 몫

    notification_inbox_service.log_partner_daily_spending(db, today=date(2026, 10, 8), now=datetime(2026, 10, 8, 20, 15))
    notification_inbox_service.log_partner_daily_spending(db, today=date(2026, 10, 9), now=datetime(2026, 10, 9, 20, 0))

    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "partner_daily_spending").order_by(NotificationLog.id)
    details = [log.detail.splitlines()[0] for log in logs]
    assert details == [
        "하루 동안 지은님이 지출 2건, 5,000원을 기록했어요 (공통 2건)",
        "하루 동안 지은님이 지출 1건, 4,000원을 기록했어요 (공통 1건)",
    ]


def test_partner_daily_spending_respects_toggle(seeded_db):
    from app.services import notification_settings_service

    db, food = seeded_db["db"], seeded_db["food"]
    spouse = _spouse(db)
    _expense(db, spouse, food, "1000", created_at=_DAY)
    notification_settings_service.set_prefs(db, {"partner_daily_spending": False}, spouse.id)

    assert notification_inbox_service.log_partner_daily_spending(db, today=_DAY.date(), now=_NOW) == 0


def test_missed_partner_daily_spending_fills_closed_days_once(seeded_db):
    """트리거가 이틀 건너뛰어도 닫힌 날마다 요약이 하나씩 — 아직 열려 있는 날(8일 20:00 이후)은 건드리지 않는다."""
    db, food = seeded_db["db"], seeded_db["food"]
    spouse = _spouse(db)
    _expense(db, spouse, food, "1000", created_at=datetime(2026, 10, 5, 12, 0))  # 채우는 범위(3일) 밖
    _expense(db, spouse, food, "2000", created_at=datetime(2026, 10, 6, 12, 0))
    _expense(db, spouse, food, "3000", created_at=datetime(2026, 10, 8, 14, 0))
    _expense(db, spouse, food, "4000", created_at=datetime(2026, 10, 8, 21, 0))
    now = datetime(2026, 10, 9, 3, 59)

    assert notification_inbox_service.log_missed_partner_daily_spending(db, last_day=date(2026, 10, 8), now=now) == 2
    assert notification_inbox_service.log_missed_partner_daily_spending(db, last_day=date(2026, 10, 8), now=now) == 0

    logs = db.query(NotificationLog).filter(NotificationLog.notif_type == "partner_daily_spending").order_by(NotificationLog.id)
    assert [log.year_month[:10] for log in logs] == ["2026-10-06", "2026-10-08"]
