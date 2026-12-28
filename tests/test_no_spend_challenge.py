"""무지출 챌린지 — 챌린지 기간(시작일 ~ 종료일, 오늘은 빼고 어제까지) 중 생활비를 안 쓴 날 수가 목표 날 수에 닿으면 성공."""

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.notification_log import NotificationLog
from app.services import goal_progress_service, goal_service, no_spend_service, notification_service
from app.services.goal_service import NoSpendChallengeError
from tests.factories import make_transaction

TODAY = date(2026, 8, 6)


def _challenge(db, user, *, days=4, start=date(2026, 8, 1), end=date(2026, 8, 10), name="무지출 챌린지"):
    return goal_service.create_goal(
        db,
        priority=1,
        name=name,
        target_age=None,
        required_amount=Decimal("300000"),  # 무시된다
        monthly_saving_amount=Decimal("0"),
        target_date=end,
        kind="challenge",
        start_date=start,
        created_by_id=user.id,
        challenge_metric="no_spend_days",
        target_days=days,
        now=datetime(2026, 8, 1, 9),
    )


@pytest.fixture
def setup(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    make_transaction(db, user, seeded_db["food"], "5000", date(2026, 7, 20))  # 가구 첫 기록
    make_transaction(db, user, seeded_db["food"], "12000", date(2026, 8, 2))  # 생활비 — 쓴 날
    make_transaction(db, user, seeded_db["rent"], "500000", date(2026, 8, 3))  # 고정비는 무지출을 깨지 않는다
    make_transaction(db, user, seeded_db["events"], "50000", date(2026, 8, 6))  # 오늘 — 아직 세지 않는다
    return db, user, seeded_db


def test_counts_no_spend_days_from_start_to_yesterday(setup):
    db, user, _ = setup
    goal = _challenge(db, user, days=5)

    out = goal_progress_service.to_out(db, goal, TODAY)

    # 8/1~8/5 중 생활비를 쓴 날은 8/2뿐
    assert (out["challenge_metric"], out["current_days"], out["target_days"]) == ("no_spend_days", 4, 5)
    assert out["progress_pct"] == Decimal("80")
    assert goal.required_amount == 0  # 금액 칸은 쓰지 않는다
    assert (out["current_amount"], out["eta_year_month"], out["suggested_monthly_amount"]) == (Decimal("0"), None, None)
    assert out["effective_status"] == "active"


def test_ended_challenge_counts_only_its_period_and_skips_days_before_the_first_record(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    make_transaction(db, user, seeded_db["food"], "5000", date(2026, 8, 3))  # 첫 기록 — 8/1·8/2는 세지 않는다
    goal = _challenge(db, user, days=3, end=date(2026, 8, 5))

    # 기간이 끝났으면 종료일까지만: 8/3(씀) 빼고 8/4·8/5
    out = goal_progress_service.to_out(db, goal, date(2026, 8, 20))
    assert out["current_days"] == 2
    assert out["effective_status"] == "expired"


def test_reaching_the_days_succeeds_and_celebrates_in_days(setup, gmail_disconnected):
    db, user, _ = setup
    goal = _challenge(db, user, days=4)
    assert goal.status == "active"  # 만든 날(8/1)엔 셀 날이 없다

    # 저장·20시 안전망 전에도 화면은 성공으로 보인다
    assert goal_progress_service.to_out(db, goal, TODAY)["effective_status"] == "succeeded"

    [done] = goal_service.sync_challenge_statuses(db, now=datetime(2026, 8, 6, 20))
    assert done.id == goal.id and goal.status == "succeeded"

    assert notification_service.check_all_goal_milestones(db, today=TODAY) == 1
    assert goal.achieved_on == TODAY
    [log] = db.query(NotificationLog).filter(NotificationLog.notif_type == "challenge_success").all()
    assert "무지출 4일 / 목표 4일" in log.detail
    assert "원" not in log.detail


def test_list_reads_spent_days_once_for_several_challenges(setup):
    db, user, _ = setup
    first = _challenge(db, user, days=3, end=date(2026, 8, 4), name="첫 주")
    second = _challenge(db, user, days=5, start=date(2026, 8, 3), name="둘째 주")

    with patch.object(no_spend_service, "spent_days", wraps=no_spend_service.spent_days) as spent:
        rows = goal_progress_service.list_out(db, [first, second], TODAY)
    assert spent.call_count == 1
    assert [r["current_days"] for r in rows] == [3, 3]  # 8/1·8/3·8/4 | 8/3·8/4·8/5


def test_archive_freezes_the_days(setup):
    db, user, seeded = setup
    goal = _challenge(db, user, days=9)
    goal_service.archive_goal(db, goal.id, release_funding=True, now=datetime(2026, 8, 6, 9))
    make_transaction(db, user, seeded["food"], "3000", date(2026, 8, 4))  # 보관 뒤 적은 지출은 바꾸지 않는다

    assert goal_progress_service.to_out(db, goal, date(2026, 8, 9))["current_days"] == 4


def test_rules(setup):
    db, user, _ = setup
    with pytest.raises(NoSpendChallengeError, match="챌린지에만"):
        goal_service.create_goal(
            db, priority=1, name="x", target_age=None, required_amount=Decimal("0"),
            monthly_saving_amount=Decimal("0"), challenge_metric="no_spend_days", target_days=3,
            start_date=date(2026, 8, 1), target_date=date(2026, 8, 10),
        )
    with pytest.raises(NoSpendChallengeError, match=r"기간\(10일\)"):
        _challenge(db, user, days=11)
    with pytest.raises(NoSpendChallengeError, match="목표 날 수"):
        _challenge(db, user, days=None)


def test_update_keeps_or_changes_the_days(setup):
    db, user, _ = setup
    goal = _challenge(db, user, days=5)

    def update(**kw):
        return goal_service.update_goal(
            db, goal.id, 1, "무지출 챌린지", None, Decimal("100000"), Decimal("0"),
            target_date=date(2026, 8, 10), start_date=date(2026, 8, 1), now=datetime(2026, 8, 6, 9), **kw,
        )

    update()
    assert (goal.target_days, goal.required_amount, goal.challenge_metric) == (5, 0, "no_spend_days")
    update(target_days=4)
    assert goal.target_days == 4
    assert goal.status == "succeeded"  # 이미 4일을 채웠다
    with pytest.raises(NoSpendChallengeError):
        update(target_days=20)


def test_amount_challenge_is_unchanged(setup):
    db, user, _ = setup
    goal = goal_service.create_goal(
        db, priority=1, name="외식비", target_age=None, required_amount=Decimal("300000"),
        monthly_saving_amount=Decimal("0"), kind="challenge", start_date=date(2026, 8, 1),
        target_date=date(2026, 8, 31), target_days=5,
    )
    out = goal_progress_service.to_out(db, goal, TODAY)
    assert (goal.challenge_metric, goal.target_days) == ("amount", None)
    assert (out["challenge_metric"], out["target_days"], out["current_days"]) == ("amount", None, None)
