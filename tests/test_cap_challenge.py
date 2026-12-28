"""지출 상한 챌린지 — 묶은 카테고리의 기간 중 지출 합(환불 차감·저축 제외)이 상한을 넘지 않은 채 기간을 마치면 성공, 넘으면
바로 "넘었어요"(저장하지 않고 매번 계산). 진행률이 쓴 비율이라 상한에 닿아도 성공으로 축하하지 않는다."""

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.services import (
    goal_progress_service,
    goal_service,
    notification_service,
    transaction_refund_service,
    year_review_service,
)
from app.services.goal_service import CapChallengeError
from tests.factories import make_transaction

TODAY = date(2026, 8, 6)
CREATED = datetime(2026, 8, 1, 9)


@pytest.fixture
def setup(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cafe = Category(name="카페", type="variable", color="#888888")
    db.add(cafe)
    db.commit()
    return db, user, {**seeded_db, "cafe": cafe}


def _challenge(db, categories, *, cap="100000", start=date(2026, 8, 1), end=date(2026, 8, 31), name="외식 줄이기", **kw):
    return goal_service.create_goal(
        db,
        priority=1,
        name=name,
        target_age=None,
        required_amount=Decimal(cap),
        monthly_saving_amount=Decimal("0"),
        current_amount=Decimal("50000"),  # 무시된다 — 쓴 돈은 가계부에서
        target_date=end,
        kind="challenge",
        start_date=start,
        challenge_metric="category_cap",
        category_ids=[c.id for c in categories],
        now=kw.pop("now", CREATED),
        **kw,
    )


def _logs(db, notif_type):
    return db.query(NotificationLog).filter(NotificationLog.notif_type == notif_type).order_by(NotificationLog.id).all()


def test_sums_the_chosen_categories_in_the_period(setup):
    db, user, s = setup
    goal = _challenge(db, [s["food"], s["cafe"]])
    make_transaction(db, user, s["food"], "30000", date(2026, 8, 2))
    make_transaction(db, user, s["cafe"], "5000", date(2026, 8, 6))  # 오늘 쓴 돈도 센다
    make_transaction(db, user, s["food"], "9000", date(2026, 7, 31))  # 기간 전
    make_transaction(db, user, s["rent"], "500000", date(2026, 8, 3))  # 다른 카테고리
    make_transaction(db, user, s["food"], "7000", date(2026, 8, 20))  # 미리 적은 미래 지출
    tx = make_transaction(db, user, s["food"], "10000", date(2026, 8, 4))
    transaction_refund_service.create_refund(db, tx.id, user_id=user.id, amount=Decimal("4000"), transaction_date=TODAY)

    out = goal_progress_service.to_out(db, goal, TODAY)

    assert goal.manual_current_amount == 0
    assert (out["challenge_metric"], out["category_ids"]) == ("category_cap", sorted([s["food"].id, s["cafe"].id]))
    assert out["current_amount"] == Decimal("41000")  # 30000 + 5000 + 10000 − 4000
    assert out["remaining_amount"] == Decimal("59000")
    assert out["progress_pct"] == Decimal("41")
    assert (out["effective_status"], out["eta_year_month"], out["suggested_monthly_amount"]) == ("active", None, None)


def test_going_over_shows_exceeded_without_saving_and_undoing_brings_it_back(setup):
    db, user, s = setup
    goal = _challenge(db, [s["food"]], cap="20000")
    make_transaction(db, user, s["food"], "15000", date(2026, 8, 2))
    over = make_transaction(db, user, s["food"], "6000", date(2026, 8, 3))

    out = goal_progress_service.to_out(db, goal, TODAY)
    assert (out["effective_status"], out["remaining_amount"], out["progress_pct"]) == ("exceeded", 0, 100)
    assert goal.status == "active"  # 저장하지 않는다

    transaction_refund_service.create_refund(db, over.id, user_id=user.id, amount=Decimal("6000"), transaction_date=TODAY)
    assert goal_progress_service.to_out(db, goal, TODAY)["effective_status"] == "active"


def test_reaching_the_cap_is_not_a_success(setup, gmail_disconnected):
    """진행률 100%(상한에 딱 닿음)는 성공이 아니다 — 금액 목표처럼 판정하면 상한을 다 쓴 순간 축하가 나간다."""
    db, user, s = setup
    goal = _challenge(db, [s["food"]], cap="20000")
    make_transaction(db, user, s["food"], "20000", date(2026, 8, 2))

    goal_service.sync_challenge_statuses(db, now=datetime(2026, 8, 6, 20))
    assert notification_service.check_all_goal_milestones(db, today=TODAY) == 0
    assert (goal.status, goal.achieved_on) == ("active", None)
    assert _logs(db, "challenge_success") == []


def test_finishing_under_the_cap_succeeds_the_next_day_and_celebrates_once(setup, gmail_disconnected):
    db, user, s = setup
    goal = _challenge(db, [s["food"]], cap="50000", end=date(2026, 8, 10))
    make_transaction(db, user, s["food"], "32000", date(2026, 8, 9))

    # 종료일 당일엔 아직 진행 중
    assert goal_service.sync_challenge_statuses(db, now=datetime(2026, 8, 10, 20)) == []
    # 다음 날 아침 화면은 이미 성공, 20시 안전망이 저장·축하
    assert goal_progress_service.to_out(db, goal, date(2026, 8, 11))["effective_status"] == "succeeded"
    [done] = goal_service.sync_challenge_statuses(db, now=datetime(2026, 8, 11, 20))
    assert done.id == goal.id and goal.status == "succeeded"
    assert notification_service.check_all_goal_milestones(db, today=date(2026, 8, 11)) == 1
    assert notification_service.check_all_goal_milestones(db, today=date(2026, 8, 12)) == 0
    assert goal.achieved_on == date(2026, 8, 11)
    [log] = _logs(db, "challenge_success")
    assert "지출 상한 챌린지 성공" in log.detail
    assert "쓴 돈 32,000원 / 상한 50,000원" in log.detail
    [achieved] = year_review_service._goals_achieved(db, date(2026, 1, 1), date(2026, 12, 31))
    assert (achieved["challenge_metric"], achieved["required_amount"]) == ("category_cap", Decimal("50000"))


def test_exceeded_challenge_never_succeeds_after_the_end(setup, gmail_disconnected):
    db, user, s = setup
    goal = _challenge(db, [s["food"]], cap="10000", end=date(2026, 8, 10))
    make_transaction(db, user, s["food"], "12000", date(2026, 8, 5))

    assert goal_service.sync_challenge_statuses(db, now=datetime(2026, 8, 11, 20)) == []
    assert goal_progress_service.to_out(db, goal, date(2026, 8, 20))["effective_status"] == "exceeded"


def test_warns_at_80_pct_and_again_when_over_once_each(setup):
    db, user, s = setup
    goal = _challenge(db, [s["food"], s["cafe"]], cap="100000")
    make_transaction(db, user, s["food"], "70000", date(2026, 8, 2))
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 0

    make_transaction(db, user, s["cafe"], "15000", date(2026, 8, 3))  # 85%
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 1
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 0
    [warn] = _logs(db, "cap_challenge_warning")
    assert (warn.related_type, warn.related_id) == ("goal", goal.id)
    assert "상한의 85%" in warn.detail and "남은 여유 15,000원" in warn.detail

    make_transaction(db, user, s["food"], "20000", date(2026, 8, 4))  # 105,000원
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 1
    assert "상한을 넘었어요" in _logs(db, "cap_challenge_warning")[-1].detail
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 0


def test_saving_an_expense_checks_only_challenges_of_that_category(setup):
    db, user, s = setup
    _challenge(db, [s["cafe"]], cap="10000")
    tx = make_transaction(db, user, s["food"], "90000", date(2026, 8, 2))
    with patch.object(notification_service, "today_kst", return_value=TODAY):
        notification_service.alert_budget_after_transaction_save(db, tx)
        assert _logs(db, "cap_challenge_warning") == []

        tx = make_transaction(db, user, s["cafe"], "9000", date(2026, 8, 3))
        notification_service.alert_budget_after_transaction_save(db, tx)
    assert len(_logs(db, "cap_challenge_warning")) == 1


def test_no_alert_when_the_toggle_is_off_or_outside_the_period(setup):
    db, user, s = setup
    _challenge(db, [s["food"]], cap="10000", start=date(2026, 8, 10))
    make_transaction(db, user, s["food"], "20000", date(2026, 8, 12))
    assert notification_service.check_cap_challenge_alerts(db, today=TODAY) == 0  # 시작 전
    with patch.object(notification_service.notification_settings_service, "is_enabled", return_value=False):
        assert notification_service.check_cap_challenge_alerts(db, today=date(2026, 8, 12)) == 0


def test_rules(setup):
    db, user, s = setup
    with pytest.raises(CapChallengeError, match="하나 이상"):
        _challenge(db, [])
    with pytest.raises(CapChallengeError, match="지출 카테고리가 아니라"):
        _challenge(db, [s["salary"]])
    saving = Category(name="적금", type="fixed", is_savings=True)
    off = Category(name="안 쓰는 것", type="variable", is_active=False)
    db.add_all([saving, off])
    db.commit()
    with pytest.raises(CapChallengeError, match="지출 카테고리가 아니라"):
        _challenge(db, [saving])
    with pytest.raises(CapChallengeError, match="쓰지 않는 카테고리"):
        _challenge(db, [off])
    with pytest.raises(CapChallengeError, match="0원보다"):
        _challenge(db, [s["food"]], cap="0")
    with pytest.raises(CapChallengeError, match="시작일과 종료일"):
        _challenge(db, [s["food"]], start=None)
    with pytest.raises(CapChallengeError, match="종료일이 지난"):
        _challenge(db, [s["food"]], end=date(2026, 7, 31))
    with pytest.raises(CapChallengeError, match="챌린지에만"):
        goal_service.create_goal(
            db, priority=1, name="x", target_age=None, required_amount=Decimal("1000"),
            monthly_saving_amount=Decimal("0"), challenge_metric="category_cap", category_ids=[s["food"].id],
            start_date=date(2026, 8, 1), target_date=date(2026, 8, 10),
        )
    with pytest.raises(CapChallengeError, match="상한 챌린지에만"):
        goal_service.create_goal(
            db, priority=1, name="x", target_age=None, required_amount=Decimal("1000"),
            monthly_saving_amount=Decimal("0"), category_ids=[s["food"].id],
        )


def test_update_keeps_or_replaces_the_categories(setup):
    db, user, s = setup
    goal = _challenge(db, [s["food"]], cap="30000")
    make_transaction(db, user, s["cafe"], "40000", date(2026, 8, 2))

    def update(**kw):
        return goal_service.update_goal(
            db, goal.id, 1, "외식 줄이기", None, Decimal(kw.pop("cap", "30000")), Decimal("0"),
            current_amount=Decimal("999"), target_date=date(2026, 8, 31), start_date=date(2026, 8, 1),
            now=datetime(2026, 8, 6, 9), **kw,
        )

    update()
    assert goal_progress_service.cap_category_ids(db, [goal.id])[goal.id] == [s["food"].id]
    assert goal.manual_current_amount == 0

    update(category_ids=[s["cafe"].id])
    out = goal_progress_service.to_out(db, goal, TODAY)
    assert (out["category_ids"], out["effective_status"]) == ([s["cafe"].id], "exceeded")
    update(cap="50000")
    assert goal_progress_service.to_out(db, goal, TODAY)["effective_status"] == "active"

    # 이미 묶은 카테고리는 그 사이 비활성화해도 그대로 둘 수 있다
    s["cafe"].is_active = False
    db.commit()
    update(category_ids=[s["cafe"].id, s["food"].id])
    with pytest.raises(CapChallengeError):
        update(category_ids=[])


def test_archive_freezes_the_spent_amount(setup):
    db, user, s = setup
    goal = _challenge(db, [s["food"]])
    make_transaction(db, user, s["food"], "12000", date(2026, 8, 2))
    goal_service.archive_goal(db, goal.id, release_funding=True, now=datetime(2026, 8, 6, 9))
    make_transaction(db, user, s["food"], "3000", date(2026, 8, 4))

    assert goal_progress_service.to_out(db, goal, date(2026, 8, 9))["current_amount"] == Decimal("12000")


def test_several_challenges_read_spending_once(setup, count_selects):
    db, user, s = setup
    make_transaction(db, user, s["food"], "10000", date(2026, 8, 2))
    make_transaction(db, user, s["cafe"], "3000", date(2026, 8, 3))
    first = _challenge(db, [s["food"]], name="외식")
    second = _challenge(db, [s["food"], s["cafe"]], start=date(2026, 8, 3), name="외식·카페")

    def measure(goals):
        with count_selects() as n:
            rows = goal_progress_service.list_out(db, goals, TODAY)
        return n[0], rows

    measure([first, second])  # 만든 뒤 만료된 속성을 다시 읽는 것은 빼고 센다
    one, _ = measure([first])
    two, rows = measure([first, second])
    assert one == two
    assert [r["current_amount"] for r in rows] == [Decimal("10000"), Decimal("3000")]


def test_deleting_the_challenge_removes_its_category_links(setup):
    db, _, s = setup
    goal = _challenge(db, [s["food"]])
    goal_service.delete_goal(db, goal.id)
    assert goal_progress_service.cap_category_ids(db, [goal.id])[goal.id] == []
