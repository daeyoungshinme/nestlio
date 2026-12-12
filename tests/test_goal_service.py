from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.category import Category
from app.models.financial_goal import FinancialGoal
from app.services import (
    account_service,
    goal_progress_service,
    goal_service,
    loan_service,
    savings_product_service,
    transaction_service,
)
from app.services.growlio_client import GrowlioNotConfiguredError, GrowlioRequestError
from tests.factories import make_challenge


def test_create_goal_uses_manual_current_amount_when_unlinked(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("500000"), current_amount=Decimal("1000000")
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("1000000")
    assert goal_progress_service.funding_source_breakdown(db, goal) == []


def test_linked_goal_current_amount_follows_product_balance(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "청약통장", Decimal("3000000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="내집마련",
        target_age=40,
        required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("500000"),
        current_amount=Decimal("999"),  # 연동 상태에서는 무시되고 상품 잔액이 쓰인다
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("3000000")
    assert [fs["name"] for fs in goal_progress_service.funding_source_breakdown(db, goal)] == ["청약통장"]

    savings_product_service.adjust_balance(db, product.id, Decimal("500000"))
    db.refresh(goal)
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("3500000")


def test_goal_linked_to_multiple_products_sums_their_balances(seeded_db):
    db = seeded_db["db"]
    product_a = savings_product_service.create_product(db, "남편 적금", Decimal("2000000"), Decimal("100000"))
    product_b = savings_product_service.create_product(db, "아내 적금", Decimal("1500000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("200000"),
        funding_sources=[
            {"type": "savings_product", "id": product_a.id},
            {"type": "savings_product", "id": product_b.id},
        ],
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("3500000")
    breakdown = goal_progress_service.funding_source_breakdown(db, goal)
    assert {fs["id"] for fs in breakdown} == {product_a.id, product_b.id}
    assert {fs["name"] for fs in breakdown} == {"남편 적금", "아내 적금"}


def test_unlinking_goal_falls_back_to_manual_amount(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("2000000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("200000"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("2000000")

    updated = goal_service.update_goal(
        db,
        goal.id,
        1,
        "여행자금",
        None,
        Decimal("5000000"),
        Decimal("200000"),
        current_amount=Decimal("1500000"),
        funding_sources=[],
    )
    assert goal_progress_service.compute_current_amount(db, updated) == Decimal("1500000")
    assert goal_progress_service.funding_source_breakdown(db, updated) == []


# --- 저축상품 월 계획액: 원본은 상품(계획 탭)이고 목표 저장이 상품 값을 덮어쓰지 않는다 ---


def test_linking_savings_product_keeps_product_monthly_plan(seeded_db):
    """목표의 monthly_saving_amount는 상품 미연동 목표에만 쓰인다 — 연동 상품의 월 계획액은 계획 탭(상품 월 계획)이
    유일한 원본이라, 목표를 만들거나 고쳐도 상품 값을 건드리지 않는다(예전엔 상품 1개 연동 시 덮어썼다)."""
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("50000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("200000"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    goal_service.update_goal(
        db,
        goal.id,
        1,
        "여행자금",
        None,
        Decimal("5000000"),
        Decimal("300000"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )

    db.refresh(product)
    assert product.monthly_saving_amount == Decimal("50000")


def test_linking_savings_product_already_linked_to_another_goal_raises(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("50000"))
    goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("200000"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    with pytest.raises(goal_service.DuplicateFundingSourceProductError):
        goal_service.create_goal(
            db,
            priority=1,
            name="내집마련",
            target_age=40,
            required_amount=Decimal("100000000"),
            monthly_saving_amount=Decimal("500000"),
            funding_sources=[{"type": "savings_product", "id": product.id}],
        )


def test_linked_account_balance_is_added(seeded_db):
    db = seeded_db["db"]
    account = account_service.create_account(db, "생활비 통장", "bank", Decimal("1000000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("200000"),
        funding_sources=[{"type": "account", "id": account.id}],
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("1000000")


def test_linked_loan_balance_is_subtracted(seeded_db):
    db = seeded_db["db"]
    savings = savings_product_service.create_product(db, "청약통장", Decimal("3000000"), Decimal("100000"))
    loan = loan_service.create_loan(
        db, "전세대출", Decimal("1000000"), Decimal("50000"), None, None, None, None
    )
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="내집마련",
        target_age=40,
        required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("500000"),
        funding_sources=[
            {"type": "savings_product", "id": savings.id},
            {"type": "loan", "id": loan.id},
        ],
    )
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("2000000")
    breakdown = {fs["type"]: fs["amount"] for fs in goal_progress_service.funding_source_breakdown(db, goal)}
    assert breakdown["loan"] == Decimal("-1000000")


def test_mixed_funding_sources_match_net_worth_scope(seeded_db):
    """계좌+저축상품 전체와 대출 전체를 연동하면 net_worth_service.compute_current와 같은 값이 나와야 한다."""
    from app.services import net_worth_service

    db = seeded_db["db"]
    account = account_service.create_account(db, "생활비 통장", "bank", Decimal("1000000"))
    savings = savings_product_service.create_product(db, "청약통장", Decimal("3000000"), Decimal("100000"))
    loan = loan_service.create_loan(db, "전세대출", Decimal("500000"), Decimal("50000"), None, None, None, None)

    goal = goal_service.create_goal(
        db,
        priority=1,
        name="순자산 목표",
        target_age=None,
        required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("0"),
        funding_sources=[
            {"type": "account", "id": account.id},
            {"type": "savings_product", "id": savings.id},
            {"type": "loan", "id": loan.id},
        ],
    )

    net_worth = net_worth_service.compute_current(db)
    assert goal_progress_service.compute_current_amount(db, goal) == net_worth["net_worth"]


def test_compute_months_remaining_none_without_target_date():
    assert goal_progress_service.compute_months_remaining(date(2026, 1, 1), None) is None


def test_compute_months_remaining_counts_whole_months():
    assert goal_progress_service.compute_months_remaining(date(2026, 1, 15), date(2027, 7, 1)) == 18


def test_compute_months_remaining_clamps_to_zero_when_target_date_passed():
    assert goal_progress_service.compute_months_remaining(date(2026, 6, 1), date(2026, 1, 1)) == 0


def test_compute_suggested_monthly_amount_none_when_no_months_remaining():
    assert goal_progress_service.compute_suggested_monthly_amount(Decimal("0"), Decimal("1000000"), None) is None
    assert goal_progress_service.compute_suggested_monthly_amount(Decimal("0"), Decimal("1000000"), 0) is None


def test_compute_suggested_monthly_amount_divides_remaining_by_months():
    result = goal_progress_service.compute_suggested_monthly_amount(Decimal("200000"), Decimal("2000000"), 6)
    assert result == Decimal("300000")


def test_compute_suggested_monthly_amount_clamps_to_zero_when_already_met():
    result = goal_progress_service.compute_suggested_monthly_amount(Decimal("3000000"), Decimal("2000000"), 6)
    assert result == Decimal("0")


def test_to_out_includes_derived_fields_when_target_date_set(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("1200000"),
        monthly_saving_amount=Decimal("0"),
        current_amount=Decimal("0"),
        target_date=date(2026, 7, 1),
    )
    out = goal_progress_service.to_out(db, goal, today=date(2026, 1, 1))
    assert out["target_date"] == date(2026, 7, 1)
    assert out["months_remaining"] == 6
    assert out["suggested_monthly_amount"] == Decimal("200000")


def test_to_out_derived_fields_are_none_without_target_date(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="여행자금", target_age=None, required_amount=Decimal("1200000"), monthly_saving_amount=Decimal("0"))
    out = goal_progress_service.to_out(db, goal, today=date(2026, 1, 1))
    assert out["target_date"] is None
    assert out["months_remaining"] is None
    assert out["suggested_monthly_amount"] is None


# --- compute_eta_year_month / compute_ahead_behind_months: 선형 ETA (옛 복리 프로젝션 대체) -----

def test_eta_this_month_when_already_met():
    assert (
        goal_progress_service.compute_eta_year_month(date(2026, 3, 15), Decimal("1200000"), Decimal("1000000"), Decimal("100000"))
        == "2026-03"
    )


def test_eta_none_when_no_monthly_saving_and_unmet():
    assert (
        goal_progress_service.compute_eta_year_month(date(2026, 3, 1), Decimal("0"), Decimal("1000000"), Decimal("0")) is None
    )


def test_eta_ceils_remaining_months():
    # 남은 250,000 / 월 100,000 -> 2.5 -> 3개월 -> 2026-01 + 3 = 2026-04
    assert (
        goal_progress_service.compute_eta_year_month(date(2026, 1, 1), Decimal("750000"), Decimal("1000000"), Decimal("100000"))
        == "2026-04"
    )


def test_ahead_behind_positive_when_eta_before_target():
    # ETA 2026-04, 목표일 2026-07 -> 3개월 빠름
    assert goal_progress_service.compute_ahead_behind_months("2026-04", date(2026, 7, 20)) == 3
    assert goal_progress_service.compute_ahead_behind_months("2026-10", date(2026, 7, 20)) == -3
    assert goal_progress_service.compute_ahead_behind_months(None, date(2026, 7, 20)) is None
    assert goal_progress_service.compute_ahead_behind_months("2026-04", None) is None


def test_to_out_includes_eta_fields(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="여행자금", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"),
        current_amount=Decimal("750000"), target_date=date(2026, 7, 1),
    )
    out = goal_progress_service.to_out(db, goal, today=date(2026, 1, 1))
    assert out["eta_year_month"] == "2026-04"
    assert out["ahead_behind_months"] == 3


# --- fetch_growlio_goal_settings: proxy for growlio 투자목표 프리필 -----------------------------


def test_fetch_growlio_goal_settings_returns_growlio_response():
    payload = {"is_configured": True, "goal_amount": 100000000.0}
    with patch("app.services.goal_service.growlio_client.fetch_investment_goal", return_value=payload):
        result = goal_service.fetch_growlio_goal_settings("token")

    assert result["is_configured"] is True
    assert result["goal_amount"] == 100000000.0
    assert result["goal_start_date"] is None


@pytest.mark.parametrize(
    "payload",
    [{}, {"is_configured": True, "goal_amount": "많이"}, {"is_configured": True, "goal_start_date": "언젠가"}, []],
)
def test_fetch_growlio_goal_settings_malformed_response_is_502_not_500(payload):
    """원본 dict를 그대로 넘기면 형태가 다를 때 응답 직렬화에서 500이 났다 — 다른 growlio 실패처럼 502."""
    with patch("app.services.goal_service.growlio_client.fetch_investment_goal", return_value=payload):
        with pytest.raises(GrowlioRequestError):
            goal_service.fetch_growlio_goal_settings("token")


def test_fetch_growlio_goal_settings_propagates_not_configured_error():
    with patch(
        "app.services.goal_service.growlio_client.fetch_investment_goal",
        side_effect=GrowlioNotConfiguredError("not configured"),
    ):
        with pytest.raises(GrowlioNotConfiguredError):
            goal_service.fetch_growlio_goal_settings("token")


# --- kind="challenge": 단기 부부 챌린지 (옛 Challenge 모델을 흡수) -------------------------------

NOW = datetime(2026, 8, 3, 12, 0, 0)


def test_create_challenge_defaults_to_active(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user)

    assert challenge.kind == "challenge"
    assert challenge.status == "active"
    assert challenge.completed_at is None
    assert challenge.created_by_id == user.id


def test_regular_goal_has_no_effective_status(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("500000"))
    assert goal_progress_service.effective_status(goal, today=date(2026, 8, 15)) is None


def test_update_challenge_progress_below_target_stays_active(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, target=Decimal("300000"))

    updated = goal_service.update_goal(
        db, challenge.id, 1, challenge.name, None, Decimal("300000"), Decimal("0"),
        current_amount=Decimal("150000"), target_date=challenge.target_date,
        start_date=challenge.start_date, now=NOW,
    )

    assert updated.status == "active"
    assert updated.completed_at is None
    assert goal_progress_service.compute_progress_pct(Decimal("150000"), Decimal("300000")) == Decimal("50")


def test_update_challenge_progress_reaching_target_succeeds(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, target=Decimal("300000"))

    updated = goal_service.update_goal(
        db, challenge.id, 1, challenge.name, None, Decimal("300000"), Decimal("0"),
        current_amount=Decimal("300000"), target_date=challenge.target_date,
        start_date=challenge.start_date, now=NOW,
    )

    assert updated.status == "succeeded"
    assert updated.completed_at == NOW


def test_challenge_effective_status_active_within_period(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, start=date(2026, 8, 1), end=date(2026, 8, 31))
    assert goal_progress_service.effective_status(challenge, today=date(2026, 8, 15)) == "active"


def test_challenge_effective_status_expired_after_end_date(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, start=date(2026, 8, 1), end=date(2026, 8, 31))
    assert goal_progress_service.effective_status(challenge, today=date(2026, 9, 1)) == "expired"


def test_challenge_effective_status_succeeded_ignores_end_date(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user, target=Decimal("100000"), start=date(2026, 8, 1), end=date(2026, 8, 31))
    goal_service.update_goal(
        db, challenge.id, 1, challenge.name, None, Decimal("100000"), Decimal("0"),
        current_amount=Decimal("100000"), target_date=challenge.target_date,
        start_date=challenge.start_date, now=NOW,
    )
    assert goal_progress_service.effective_status(challenge, today=date(2026, 9, 1)) == "succeeded"


def test_delete_challenge(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    challenge = make_challenge(db, user)

    goal_service.delete_goal(db, challenge.id)

    assert goal_service.get_goal(db, challenge.id) is None


def test_challenge_with_linked_funding_source_succeeds_when_balance_reaches_target(seeded_db):
    """버그 회귀 테스트: funding_sources 연동 챌린지는 manual_current_amount가 아니라
    compute_current_amount(연동 잔액 합) 기준으로 완료 판정해야 한다."""
    db, user = seeded_db["db"], seeded_db["user"]
    product = savings_product_service.create_product(db, "챌린지 적금", Decimal("0"), Decimal("100000"))
    challenge = goal_service.create_goal(
        db, priority=1, name="외식비 줄이기", target_age=None, required_amount=Decimal("300000"), monthly_saving_amount=Decimal("0"),
        current_amount=Decimal("0"),  # 연동 상태에서는 무시됨
        funding_sources=[{"type": "savings_product", "id": product.id}],
        target_date=date(2026, 8, 31), kind="challenge",
        start_date=date(2026, 8, 1), created_by_id=user.id, now=NOW,
    )
    assert challenge.status == "active"  # 잔액 0원, 아직 미달성

    savings_product_service.adjust_balance(db, product.id, Decimal("300000"))
    db.refresh(challenge)

    updated = goal_service.update_goal(
        db, challenge.id, 1, challenge.name, None, Decimal("300000"), Decimal("0"),
        current_amount=Decimal("0"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
        target_date=challenge.target_date, start_date=challenge.start_date, now=NOW,
    )
    assert updated.status == "succeeded"
    assert updated.completed_at == NOW


def test_sync_challenge_statuses_transitions_challenge_without_save_event(seeded_db):
    """스케줄러 안전망: 목표를 수정하지 않아도(저장 이벤트 없이) 연동 잔액이 자연 증가해 목표액을
    넘긴 챌린지가 succeeded로 전환된다."""
    db, user = seeded_db["db"], seeded_db["user"]
    product = savings_product_service.create_product(db, "챌린지 적금", Decimal("0"), Decimal("100000"))
    challenge = goal_service.create_goal(
        db, priority=1, name="외식비 줄이기", target_age=None, required_amount=Decimal("300000"), monthly_saving_amount=Decimal("0"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
        target_date=date(2026, 8, 31), kind="challenge",
        start_date=date(2026, 8, 1), created_by_id=user.id, now=NOW,
    )

    savings_product_service.adjust_balance(db, product.id, Decimal("300000"))
    # challenge 자체는 저장(update_goal)하지 않음 — sync_challenge_statuses만 호출

    transitioned = goal_service.sync_challenge_statuses(db, now=NOW)

    assert [g.id for g in transitioned] == [challenge.id]
    db.refresh(challenge)
    assert challenge.status == "succeeded"
    assert challenge.completed_at == NOW


def test_sync_challenge_statuses_ignores_challenge_below_target(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    make_challenge(db, user, target=Decimal("300000"), current=Decimal("100000"))
    assert goal_service.sync_challenge_statuses(db, now=NOW) == []


def test_sync_challenge_statuses_query_count_does_not_grow_with_challenges(seeded_db, count_selects):
    """일일 잡이 챌린지마다 진행금액(계좌 잔액)을 따로 조회하던 N+1 — 수정 전 2개 10회, 6개 18회."""
    from app.services import account_service

    db, user = seeded_db["db"], seeded_db["user"]

    def run(n_challenges):
        for _ in range(n_challenges):
            account = account_service.create_account(db, name="통장", account_type="bank", initial_balance=Decimal("0"))
            make_challenge(db, user, funding_sources=[{"type": "account", "id": account.id}])
        db.expire_all()
        with count_selects() as n:
            goal_service.sync_challenge_statuses(db, now=NOW)
        return n[0]

    two = run(2)
    six = run(4)  # 누적 6개
    assert six == two


# --- kind="goal"의 월별 계획: 미연동은 월별 achieved 합, 연동은 거래내역 기반 자동계산 -----------------


def _create_unlinked_goal_with_monthly_targets(db, monthly_targets):
    return goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("300000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 11, 30),
        monthly_targets=monthly_targets,
    )


def test_update_monthly_target_achieved_marks_month_as_achieved_in_to_out(seeded_db):
    db = seeded_db["db"]
    goal = _create_unlinked_goal_with_monthly_targets(
        db, [{"year_month": "2026-09", "target_amount": Decimal("100000")}]
    )
    goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("100000"))
    db.refresh(goal)
    out = goal_progress_service.to_out(db, goal, today=date(2026, 9, 1))
    assert out["current_amount"] == Decimal("100000")
    assert out["monthly_targets"] == [
        {
            "year_month": "2026-09",
            "target_amount": Decimal("100000"),
            "achieved_amount": Decimal("100000"),
            "is_achieved": True,
            "is_auto_computed": False,
        }
    ]


def test_update_monthly_target_achieved_raises_when_month_not_planned(seeded_db):
    db = seeded_db["db"]
    goal = _create_unlinked_goal_with_monthly_targets(
        db, [{"year_month": "2026-09", "target_amount": Decimal("100000")}]
    )
    with pytest.raises(goal_service.MonthlyTargetNotFoundError):
        goal_service.update_monthly_target_achieved(db, goal.id, "2026-12", Decimal("1000"))


def test_update_monthly_target_achieved_returns_none_when_goal_not_found(seeded_db):
    db = seeded_db["db"]
    assert goal_service.update_monthly_target_achieved(db, 999999, "2026-09", Decimal("1000")) is None


def test_update_goal_preserves_achieved_amount_for_kept_month_and_drops_removed_month(seeded_db):
    db = seeded_db["db"]
    goal = _create_unlinked_goal_with_monthly_targets(
        db,
        [
            {"year_month": "2026-09", "target_amount": Decimal("100000")},
            {"year_month": "2026-10", "target_amount": Decimal("150000")},
        ],
    )
    goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("80000"))
    db.refresh(goal)

    updated = goal_service.update_goal(
        db,
        goal.id,
        1,
        goal.name,
        None,
        goal.required_amount,
        Decimal("0"),
        target_date=goal.target_date,
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("120000")}],
    )

    assert [(mt.year_month, mt.target_amount, mt.achieved_amount) for mt in updated.monthly_targets] == [
        ("2026-09", Decimal("120000"), Decimal("80000")),
    ]


def test_unlinked_goal_current_amount_uses_monthly_targets_when_plan_exists(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="여행자금",
        target_age=None,
        required_amount=Decimal("300000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 10, 31),
        monthly_targets=[
            {"year_month": "2026-09", "target_amount": Decimal("150000")},
            {"year_month": "2026-10", "target_amount": Decimal("150000")},
        ],
    )
    # required_amount는 월별 계획 합계로 덮어쓰지 않고 요청값 그대로 유지된다.
    assert goal.required_amount == Decimal("300000")
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("0")

    goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("100000"))
    db.refresh(goal)
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("100000")


def test_unlinked_goal_without_monthly_targets_still_uses_manual_amount(seeded_db):
    """monthly_targets 기능 도입 전에 만든 기존 목표(월별 계획 없음)는 하위호환으로 계속
    manual_current_amount를 쓴다 — 회귀 방지."""
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="내집마련", target_age=40, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("500000"), current_amount=Decimal("1000000")
    )
    assert goal.monthly_targets == []
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("1000000")


def _linked_monthly_achieved(db, goal, year_months):
    """목표 목록·상세(`to_out`)가 쓰는 실제 경로 — 거래 행을 한 번에 가져와 목표별로 나눈다."""
    rows = goal_progress_service._linked_transaction_rows(db, [goal], year_months)
    return goal_progress_service._bucket_linked_rows(goal, year_months, rows)


def test_compute_linked_monthly_achieved_sums_account_transactions_by_income_expense(seeded_db):
    db, user, salary, food = seeded_db["db"], seeded_db["user"], seeded_db["salary"], seeded_db["food"]
    account = account_service.create_account(db, "입출금통장", "checking", Decimal("0"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="비상금",
        target_age=None,
        required_amount=Decimal("1000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 9, 30),
        funding_sources=[{"type": "account", "id": account.id}],
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("500000")}],
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("300000"), transaction_date=date(2026, 9, 5), account_id=account.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 9, 10), account_id=account.id
    )
    # 이 계좌와 무관한 거래(다른 카테고리, account_id 없음)는 집계에서 제외된다.
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("999999"), transaction_date=date(2026, 9, 15))

    result = _linked_monthly_achieved(db, goal, ["2026-09"])
    assert result == {"2026-09": Decimal("250000")}


def test_compute_linked_monthly_achieved_savings_product_deposits_always_add(seeded_db):
    """저축상품 연동 거래는 항상 type="expense"로 기록되지만(체크통장->상품 이체) 상품 잔액을
    늘리는 입금이므로 income/expense와 무관하게 항상 더해진다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = Category(name="저축", type="variable", is_savings=True, sort_order=0)
    db.add(savings_category)
    db.commit()
    db.refresh(savings_category)

    product = savings_product_service.create_product(db, "청약통장", Decimal("0"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="내집마련",
        target_age=None,
        required_amount=Decimal("1000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 9, 30),
        funding_sources=[{"type": "savings_product", "id": product.id}],
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("100000")}],
    )
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("100000"),
        transaction_date=date(2026, 9, 5),
        savings_product_id=product.id,
    )

    result = _linked_monthly_achieved(db, goal, ["2026-09"])
    assert result == {"2026-09": Decimal("100000")}


def test_compute_linked_monthly_achieved_transfer_inside_goal_cancels_out(seeded_db):
    """같은 목표에 연동된 계좌 → 저축상품 이체는 목표 안에서 돈이 옮겨간 것뿐이라 달성액이 아니다.
    목표 밖 계좌에서 들어온 상품 입금은 +, 목표 계좌에서 목표 밖으로 나간 지출은 −."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    savings_category = Category(name="저축", type="variable", is_savings=True, sort_order=0)
    db.add(savings_category)
    db.commit()
    db.refresh(savings_category)

    goal_account = account_service.create_account(db, "목표통장", "checking", Decimal("0"))
    outside_account = account_service.create_account(db, "생활비통장", "checking", Decimal("0"))
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="내집마련",
        target_age=None,
        required_amount=Decimal("1000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 9, 30),
        funding_sources=[{"type": "account", "id": goal_account.id}, {"type": "savings_product", "id": product.id}],
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("100000")}],
    )

    def save(amount: str, day: int, account_id: int) -> None:
        transaction_service.create_transaction(
            db,
            user_id=user.id,
            category_id=savings_category.id,
            type_="expense",
            amount=Decimal(amount),
            transaction_date=date(2026, 9, day),
            account_id=account_id,
            savings_product_id=product.id,
        )

    save("70000", 5, goal_account.id)  # 목표 내부 이체 → 0
    save("30000", 6, outside_account.id)  # 목표 밖에서 상품으로 → +30000
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"), transaction_date=date(2026, 9, 7), account_id=goal_account.id
    )  # 목표 계좌에서 지출 → −5000

    result = _linked_monthly_achieved(db, goal, ["2026-09"])
    assert result == {"2026-09": Decimal("25000")}


def test_to_out_marks_linked_goal_monthly_targets_as_auto_computed(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    account = account_service.create_account(db, "입출금통장", "checking", Decimal("0"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="비상금",
        target_age=None,
        required_amount=Decimal("1000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 9, 30),
        funding_sources=[{"type": "account", "id": account.id}],
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("500000")}],
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("300000"), transaction_date=date(2026, 9, 5), account_id=account.id
    )
    db.refresh(goal)

    out = goal_progress_service.to_out(db, goal, today=date(2026, 9, 1))
    assert out["monthly_targets"] == [
        {
            "year_month": "2026-09",
            "target_amount": Decimal("500000"),
            "achieved_amount": Decimal("300000"),
            "is_achieved": False,
            "is_auto_computed": True,
        }
    ]


def test_linked_goal_monthly_plan_follows_savings_product_plan(seeded_db):
    """목표의 실제 월 계획액·ETA는 연동 상품의 월 계획(원본)을 따른다 — 목표에 입력한 월 저축액이 아니라."""
    from app.services import savings_product_plan_service

    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    goal = goal_service.create_goal(
        db, priority=1, name="여행", target_age=None, required_amount=Decimal("1200000"), monthly_saving_amount=Decimal("100000"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2026, "2026-01", "2026-12",
        monthly_targets=[{"year_month": "2026-07", "target_amount": Decimal("300000")}],
    )
    db.refresh(goal)

    out = goal_progress_service.to_out(db, goal, date(2026, 7, 10))

    assert out["monthly_saving_amount"] == Decimal("100000")
    assert out["planned_monthly_amount"] == Decimal("300000")
    assert out["eta_year_month"] == "2026-11"  # 1,200,000 / 300,000 = 4개월


def test_unlinked_goal_monthly_plan_is_its_own_amount(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="비상금", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("250000"))
    out = goal_progress_service.to_out(db, goal, date(2026, 7, 10))
    assert out["planned_monthly_amount"] == Decimal("250000")


@pytest.mark.parametrize(
    "current,required,monthly,annual_pct,expected",
    [
        ("0", "1200000", "100000", None, None),  # 수익률 미설정 → 복리 ETA 없음
        ("0", "1200000", "100000", "0", "2027-07"),  # 0%면 선형과 같다(12개월)
        ("10000000", "12000000", "100000", "0", "2028-03"),  # 선형 20개월
        ("10000000", "12000000", "100000", "12", "2027-05"),  # 잔액이 크면 월 복리 수익으로 10개월에 닿는다
        ("2000000", "1000000", "0", "5", "2026-07"),  # 이미 달성 → 이번 달
        ("0", "1000000000", "1000", "1", None),  # 50년 안에 못 닿으면 None
    ],
)
def test_compute_eta_with_return(current, required, monthly, annual_pct, expected):
    result = goal_progress_service.compute_eta_with_return(
        date(2026, 7, 10),
        Decimal(current),
        Decimal(required),
        Decimal(monthly),
        Decimal(annual_pct) if annual_pct is not None else None,
    )
    assert result == expected


def test_to_out_includes_eta_with_return_when_expected_return_set(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="노후", target_age=None, required_amount=Decimal("12000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("10000000"),
        expected_annual_return_pct=Decimal("12"),
    )
    out = goal_progress_service.to_out(db, goal, date(2026, 7, 10))
    assert out["expected_annual_return_pct"] == Decimal("12")
    assert out["eta_year_month"] == "2028-03"
    assert out["eta_with_return_year_month"] == "2027-05"


# --- kind="net_worth" (부부 자산증식 목표) ---------------------------------------------------------


def test_net_worth_goal_tracks_household_net_worth_and_ignores_links(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("3000000"), Decimal("100000"))
    loan_service.create_loan(db, "전세대출", Decimal("1000000"), Decimal("0"), None, None, None, None)
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="순자산 5억",
        target_age=None,
        required_amount=Decimal("500000000"),
        monthly_saving_amount=Decimal("0"),
        current_amount=Decimal("999"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
        kind="net_worth",
        monthly_targets=[{"year_month": "2026-10", "target_amount": Decimal("1")}],
    )

    expected = goal_progress_service.net_worth_now(db)
    assert goal.funding_sources == [] and goal.monthly_targets == []
    assert goal_progress_service.compute_current_amount(db, goal) == expected
    out = goal_progress_service.to_out(db, goal, date(2026, 10, 8))
    assert out["current_amount"] == expected
    assert out["funding_sources"] == []


def test_net_worth_goal_monthly_plan_is_sum_of_all_product_plans(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("300000"))
    savings_product_service.create_product(db, "ETF", Decimal("0"), Decimal("500000"), product_type="investment")
    goal = goal_service.create_goal(db, priority=1, name="순자산", target_age=None, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("0"), kind="net_worth")

    out = goal_progress_service.to_out(db, goal, date(2026, 10, 8))

    assert out["planned_monthly_amount"] == Decimal("800000")


def test_only_one_net_worth_goal_allowed(seeded_db):
    db = seeded_db["db"]
    goal_service.create_goal(db, priority=1, name="순자산", target_age=None, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("0"), kind="net_worth")
    with pytest.raises(goal_service.NetWorthGoalExistsError):
        goal_service.create_goal(db, priority=1, name="또 순자산", target_age=None, required_amount=Decimal("200000000"), monthly_saving_amount=Decimal("0"), kind="net_worth")


def test_updating_net_worth_goal_keeps_it_unlinked(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("0"))
    goal = goal_service.create_goal(db, priority=1, name="순자산", target_age=None, required_amount=Decimal("100000000"), monthly_saving_amount=Decimal("0"), kind="net_worth")

    updated = goal_service.update_goal(
        db,
        goal.id,
        1,
        "순자산 2억",
        None,
        Decimal("200000000"),
        Decimal("0"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )

    assert updated.name == "순자산 2억"
    assert updated.funding_sources == []


def test_goals_monthly_total_counts_only_unlinked_long_term_goals(seeded_db):
    from app.services.savings_coaching_service import goals_monthly_total

    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("0"))
    unlinked = goal_service.create_goal(db, priority=1, name="여행", target_age=None, required_amount=Decimal("5000000"), monthly_saving_amount=Decimal("200000"))
    linked = goal_service.create_goal(
        db,
        priority=1,
        name="내집",
        target_age=None,
        required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("700000"),  # 상품 연동 목표에 남은 옛 값 — 상품 계획이 원본이라 세지 않는다
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    challenge = goal_service.create_goal(db, priority=1, name="커피 줄이기", target_age=None, required_amount=Decimal("100000"), monthly_saving_amount=Decimal("50000"), kind="challenge")

    assert goals_monthly_total(db, [unlinked, linked, challenge]) == Decimal("200000")


def test_goals_monthly_total_skips_goal_that_already_reached_target(seeded_db):
    """다 모은 목표의 월 저축액은 저축 페이스 폴백 목표에서 빠진다 — 안 그러면 매달 '미달'로 보인다."""
    from app.services.savings_coaching_service import goals_monthly_total

    db = seeded_db["db"]
    going = goal_service.create_goal(db, priority=1, name="여행", target_age=None, required_amount=Decimal("5000000"), monthly_saving_amount=Decimal("200000"))
    done = goal_service.create_goal(
        db,
        priority=1,
        name="비상금",
        target_age=None,
        required_amount=Decimal("3000000"),
        monthly_saving_amount=Decimal("300000"),
        current_amount=Decimal("3000000"),
    )

    assert goals_monthly_total(db, [going, done]) == Decimal("200000")


def _make_linked_goals(db, user, salary, count, start):
    """계좌·저축상품 연동 + 월별 목표가 있는 목표를 count개 만든다(각자 다른 계좌·상품)."""
    for i in range(start, start + count):
        account = account_service.create_account(db, f"통장{i}", "checking", Decimal("0"))
        product = savings_product_service.create_product(db, f"적금{i}", Decimal("100000"), Decimal("10000"))
        goal_service.create_goal(
            db,
            priority=1,
            name=f"목표{i}",
            target_age=None,
            required_amount=Decimal("1000000"),
            monthly_saving_amount=Decimal("0"),
            target_date=date(2026, 12, 31),
            funding_sources=[{"type": "account", "id": account.id}, {"type": "savings_product", "id": product.id}],
            monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("100000")}],
        )
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal(10000 * (i + 1)), transaction_date=date(2026, 9, 5), account_id=account.id
        )


def test_list_out_query_count_does_not_grow_with_goal_count(seeded_db, count_selects):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    goal_service.create_goal(db, priority=1, name="수동목표", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("0"), current_amount=Decimal("5"))
    _make_linked_goals(db, user, salary, count=1, start=0)

    def measure():
        goals = goal_service.list_goals(db)
        with count_selects() as n:
            goal_progress_service.list_out(db, goals, date(2026, 9, 10))
        return n[0]

    few = measure()
    _make_linked_goals(db, user, salary, count=4, start=1)
    assert measure() == few


def test_list_out_matches_per_goal_to_out(seeded_db):
    """배치 경로(list_out)가 목표마다 따로 계산한 to_out과 같은 값을 낸다 — 한 번에 가져온 거래가 다른
    목표의 월 달성액에 섞이지 않는다."""
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    _make_linked_goals(db, user, salary, count=3, start=0)
    goals = goal_service.list_goals(db)
    today = date(2026, 9, 10)

    batched = goal_progress_service.list_out(db, goals, today)

    assert batched == [goal_progress_service.to_out(db, goal, today) for goal in goals]
    assert [out["monthly_targets"][0]["achieved_amount"] for out in batched] == [
        Decimal("10000"),
        Decimal("20000"),
        Decimal("30000"),
    ]
    assert goal_progress_service.current_amounts(db, goals) == {
        goal.id: goal_progress_service.compute_current_amount(db, goal) for goal in goals
    }


def _real_estate_with_mortgage(db, value="800000000", mortgage="300000000"):
    from app.models.loan import Loan
    from app.models.savings_product import SavingsProduct

    product = SavingsProduct(
        name="우리집",
        current_balance=Decimal(value),
        monthly_saving_amount=Decimal("0"),
        product_type="real_estate",
        growlio_account_id="re-1",
    )
    loan = Loan(name="우리집 담보대출", balance=Decimal(mortgage), monthly_payment=Decimal("0"), growlio_account_id="re-1")
    db.add_all([product, loan])
    db.commit()
    return product, loan


def test_net_worth_goal_can_exclude_real_estate_and_its_mortgage(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("3000000"), Decimal("0"))
    _real_estate_with_mortgage(db)
    goal = goal_service.create_goal(
        db, priority=1, name="순자산", target_age=None, required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("0"), kind="net_worth", exclude_real_estate=True,
    )
    with_real_estate = goal_progress_service.net_worth_now(db)

    expected = with_real_estate - Decimal("500000000")
    assert goal.exclude_real_estate is True
    assert goal_progress_service.compute_current_amount(db, goal) == expected
    assert goal_progress_service.to_out(db, goal, date(2026, 11, 7))["current_amount"] == expected
    assert goal_progress_service.current_amounts(db, [goal]) == {goal.id: expected}
    assert goal_progress_service.list_out(db, [goal], date(2026, 11, 7))[0]["exclude_real_estate"] is True

    # None이면 그대로, False로 끄면 부동산 포함.
    goal_service.update_goal(db, goal.id, 1, "순자산", None, Decimal("100000000"), Decimal("0"))
    assert goal.exclude_real_estate is True
    goal_service.update_goal(db, goal.id, 1, "순자산", None, Decimal("100000000"), Decimal("0"), exclude_real_estate=False)
    assert goal_progress_service.compute_current_amount(db, goal) == with_real_estate


def test_exclude_real_estate_is_ignored_for_other_kinds(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="집", target_age=None, required_amount=Decimal("1000"),
        monthly_saving_amount=Decimal("0"), exclude_real_estate=True,
    )
    assert goal.exclude_real_estate is False
    goal_service.update_goal(db, goal.id, 1, "집", None, Decimal("1000"), Decimal("0"), exclude_real_estate=True)
    assert goal.exclude_real_estate is False


@pytest.mark.parametrize("source", ["product", "mortgage"])
def test_real_estate_and_its_mortgage_cannot_fund_a_goal(seeded_db, source):
    db = seeded_db["db"]
    product, loan = _real_estate_with_mortgage(db)
    funding = {"type": "savings_product", "id": product.id} if source == "product" else {"type": "loan", "id": loan.id}

    with pytest.raises(goal_service.RealEstateFundingSourceError):
        goal_service.create_goal(
            db, priority=1, name="집", target_age=None, required_amount=Decimal("1000"),
            monthly_saving_amount=Decimal("0"), funding_sources=[funding],
        )


def test_funding_product_cannot_be_switched_to_real_estate(seeded_db):
    """자금원 차단을 유형만 바꿔 우회하지 못하게 — 바꾸면 시세가 진행금액에 들어가고 그 목표의 다음 저장이 400이 된다."""
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("1000"), Decimal("0"))
    goal_service.create_goal(
        db, priority=1, name="여행", target_age=None, required_amount=Decimal("5000"),
        monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "savings_product", "id": product.id}],
    )

    with pytest.raises(goal_service.RealEstateFundingSourceError):
        savings_product_service.update_product(db, product.id, "적금", None, Decimal("0"), "real_estate")
    db.rollback()
    assert db.get(type(product), product.id).product_type == "savings"
    # 다른 칸 수정·자금원이 아닌 상품의 전환은 그대로 된다
    assert savings_product_service.update_product(db, product.id, "적금2", None, Decimal("0"), "investment").name == "적금2"
    free = savings_product_service.create_product(db, "집", Decimal("0"), Decimal("0"))
    assert savings_product_service.update_product(db, free.id, "집", None, Decimal("0"), "real_estate").product_type == "real_estate"


def test_ordinary_loan_can_still_fund_a_goal(seeded_db):
    db = seeded_db["db"]
    _real_estate_with_mortgage(db)
    loan = loan_service.create_loan(db, "전세대출", Decimal("1000000"), Decimal("0"), None, None, None, None)
    goal = goal_service.create_goal(
        db, priority=1, name="대출 상환", target_age=None, required_amount=Decimal("1000"),
        monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "loan", "id": loan.id}],
    )
    assert [fs.loan_id for fs in goal.funding_sources] == [loan.id]


def test_create_goal_keeps_creator_only_for_challenges(seeded_db):
    """만든 사람은 챌린지에만 남는다 — 라우터는 항상 요청자를 넘기고 서비스가 거른다."""
    db, user = seeded_db["db"], seeded_db["user"]
    common = {"priority": 1, "target_age": None, "required_amount": Decimal("1000000"), "monthly_saving_amount": Decimal("0")}

    goal = goal_service.create_goal(db, name="여행", created_by_id=user.id, **common)
    challenge = goal_service.create_goal(
        db, name="무지출", kind="challenge", start_date=date(2026, 8, 1), created_by_id=user.id, now=NOW, **common
    )

    assert goal.created_by_id is None
    assert challenge.created_by_id == user.id


def test_deactivated_product_drops_out_of_goal_amount_and_returns_on_reactivate(seeded_db):
    # 적금 A를 해지(비활성화)하고 새 적금 B로 옮겨 연동하면, A의 멈춘 잔액이 목표에 이중으로 남으면 안 된다.
    db = seeded_db["db"]
    old = savings_product_service.create_product(db, "옛 적금", Decimal("5000000"), Decimal("100000"))
    new = savings_product_service.create_product(db, "새 적금", Decimal("5000000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="목돈",
        target_age=None,
        required_amount=Decimal("20000000"),
        monthly_saving_amount=Decimal("0"),
        funding_sources=[{"type": "savings_product", "id": old.id}, {"type": "savings_product", "id": new.id}],
    )
    savings_product_service.deactivate_product(db, old.id)
    db.refresh(goal)

    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("5000000")
    assert [fs["id"] for fs in goal_progress_service.funding_source_breakdown(db, goal)] == [new.id]
    assert len(goal.funding_sources) == 2  # 연동 행은 남긴다

    old.is_active = True
    db.commit()
    db.refresh(goal)
    assert goal_progress_service.compute_current_amount(db, goal) == Decimal("10000000")


def test_cannot_newly_link_inactive_funding_source_but_existing_link_survives_update(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("1000000"), Decimal("100000"))
    account = account_service.create_account(db, name="해지 통장", account_type="bank", initial_balance=Decimal("0"))
    account_service.deactivate_account(db, account.id)

    with pytest.raises(goal_service.FundingSourceNotFoundError):
        goal_service.create_goal(
            db,
            priority=1,
            name="목돈",
            target_age=None,
            required_amount=Decimal("5000000"),
            monthly_saving_amount=Decimal("0"),
            funding_sources=[{"type": "account", "id": account.id}],
        )
    db.rollback()

    goal = goal_service.create_goal(
        db,
        priority=1,
        name="목돈",
        target_age=None,
        required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("0"),
        funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    savings_product_service.deactivate_product(db, product.id)
    db.refresh(goal)
    # 이미 연결된 비활성 상품을 그대로 다시 보내는 수정은 거부하지 않는다.
    goal_service._apply_funding_sources(db, goal, [{"type": "savings_product", "id": product.id}])
    assert [fs.savings_product_id for fs in goal.funding_sources] == [product.id]


# --- 목표 달성 기록·보관 -----------------------------------------------------------------------------


def test_milestone_check_records_achieved_on_even_with_alerts_off(seeded_db, gmail_disconnected):
    """달성일은 알림 켜짐과 무관하게 남고, 진행금액이 내려가도 지우지 않는다."""
    from app.services import notification_service, notification_settings_service

    db, user = seeded_db["db"], seeded_db["user"]
    notification_settings_service.set_prefs(db, {"goal_milestone": False}, user.id)
    goal = goal_service.create_goal(db, priority=1, name="비상금", target_age=None, required_amount=Decimal("1000000"), monthly_saving_amount=Decimal("100000"), current_amount=Decimal("900000"))

    notification_service.check_all_goal_milestones(db, today=date(2026, 8, 1))
    assert goal.achieved_on is None

    goal.manual_current_amount = Decimal("1000000")
    db.commit()
    notification_service.check_all_goal_milestones(db, today=date(2026, 8, 2))
    assert goal.achieved_on == date(2026, 8, 2)

    goal.manual_current_amount = Decimal("500000")
    db.commit()
    notification_service.check_all_goal_milestones(db, today=date(2026, 8, 3))
    assert goal.achieved_on == date(2026, 8, 2)


def test_archive_releases_funding_and_freezes_amount(seeded_db):
    """보관하면서 연결을 풀면 그 상품을 다음 목표에 연결할 수 있고, 보관한 목표의 진행금액은 그때 값으로 남는다."""
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("3000000"), Decimal("100000"))
    done = goal_service.create_goal(
        db, priority=1, name="여행", target_age=None, required_amount=Decimal("3000000"),
        monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    with pytest.raises(goal_service.DuplicateFundingSourceProductError):
        goal_service.create_goal(
            db, priority=1, name="다음", target_age=None, required_amount=Decimal("5000000"),
            monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "savings_product", "id": product.id}],
        )

    archived = goal_service.archive_goal(db, done.id, release_funding=True, now=datetime(2026, 8, 5, 9, 0))

    assert archived.archived_at == datetime(2026, 8, 5, 9, 0)
    assert archived.funding_sources == []
    assert goal_progress_service.compute_current_amount(db, archived) == Decimal("3000000")
    nxt = goal_service.create_goal(
        db, priority=1, name="다음", target_age=None, required_amount=Decimal("5000000"),
        monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    assert [fs.savings_product_id for fs in nxt.funding_sources] == [product.id]
    # 멱등, 해제는 연결을 되살리지 않는다
    assert goal_service.archive_goal(db, done.id, release_funding=True, now=datetime(2026, 8, 6)).archived_at == datetime(2026, 8, 5, 9, 0)
    restored = goal_service.unarchive_goal(db, done.id)
    assert restored.archived_at is None and restored.funding_sources == []


def test_archive_keeps_funding_when_not_released_and_rejects_household_goals(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("1000000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db, priority=1, name="차", target_age=None, required_amount=Decimal("1000000"),
        monthly_saving_amount=Decimal("0"), funding_sources=[{"type": "savings_product", "id": product.id}],
    )
    kept = goal_service.archive_goal(db, goal.id, release_funding=False, now=datetime(2026, 8, 5))
    assert [fs.savings_product_id for fs in kept.funding_sources] == [product.id]

    net_worth = goal_service.create_goal(db, priority=1, name="순자산", target_age=None, required_amount=Decimal("1"), monthly_saving_amount=Decimal("0"), kind="net_worth")
    with pytest.raises(goal_service.GoalNotArchivableError):
        goal_service.archive_goal(db, net_worth.id, release_funding=True, now=datetime(2026, 8, 5))
    assert goal_service.archive_goal(db, 999999, release_funding=True, now=datetime(2026, 8, 5)) is None


def test_archived_or_achieved_goal_is_out_of_pace_fallback(seeded_db):
    from app.services.savings_coaching_service import goals_monthly_total

    db = seeded_db["db"]
    a = goal_service.create_goal(db, priority=1, name="A", target_age=None, required_amount=Decimal("5000000"), monthly_saving_amount=Decimal("200000"))
    b = goal_service.create_goal(db, priority=1, name="B", target_age=None, required_amount=Decimal("5000000"), monthly_saving_amount=Decimal("300000"))
    goal_service.archive_goal(db, b.id, release_funding=True, now=datetime(2026, 8, 5))

    assert goals_monthly_total(db, [a, b]) == Decimal("200000")


def test_archive_freezes_monthly_target_goal_amount(seeded_db):
    """자금원 없이 월별 달성액으로 세던 목표도 보관 뒤 진행금액이 0(manual_current_amount 기본값)으로 바뀌지 않는다."""
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="여행자금", target_age=None, required_amount=Decimal("300000"),
        monthly_saving_amount=Decimal("0"), target_date=date(2026, 10, 31),
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("300000")}],
    )
    goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("300000"))

    archived = goal_service.archive_goal(db, goal.id, release_funding=False, now=datetime(2026, 10, 1))

    assert goal_progress_service.compute_current_amount(db, archived) == Decimal("300000")
    restored = goal_service.unarchive_goal(db, goal.id)
    assert goal_progress_service.compute_current_amount(db, restored) == Decimal("300000")


def test_unarchive_released_goal_keeps_frozen_amount(seeded_db):
    """연결을 풀고 보관한 월별 목표 장기 목표 — 해제하면 진행금액이 월별 달성액 합(≈0)으로 떨어지지 않고 얼린 값을
    이어간다(차이를 마지막 달 달성액에 더함)."""
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("10000000"), Decimal("100000"))
    goal = goal_service.create_goal(
        db, priority=1, name="집", target_age=None, required_amount=Decimal("50000000"),
        monthly_saving_amount=Decimal("0"), target_date=date(2026, 12, 31),
        funding_sources=[{"type": "savings_product", "id": product.id}],
        monthly_targets=[
            {"year_month": "2026-10", "target_amount": Decimal("100000")},
            {"year_month": "2026-11", "target_amount": Decimal("100000")},
        ],
    )
    archived = goal_service.archive_goal(db, goal.id, release_funding=True, now=datetime(2026, 11, 5))
    assert goal_progress_service.compute_current_amount(db, archived) == Decimal("10000000")

    restored = goal_service.unarchive_goal(db, goal.id)

    assert restored.archived_at is None and restored.funding_sources == []
    assert goal_progress_service.compute_current_amount(db, restored) == Decimal("10000000")
    by_month = {mt.year_month: mt.achieved_amount for mt in restored.monthly_targets}
    assert by_month["2026-11"] == Decimal("10000000") - by_month["2026-10"]


def test_archived_goal_cannot_be_edited(seeded_db):
    db = seeded_db["db"]
    goal = goal_service.create_goal(
        db, priority=1, name="여행", target_age=None, required_amount=Decimal("300000"),
        monthly_saving_amount=Decimal("0"), target_date=date(2026, 10, 31),
        monthly_targets=[{"year_month": "2026-09", "target_amount": Decimal("300000")}],
    )
    goal_service.archive_goal(db, goal.id, release_funding=False, now=datetime(2026, 10, 1))

    with pytest.raises(goal_service.GoalArchivedError):
        goal_service.update_goal(
            db, goal.id, priority=1, name="바꿈", target_age=None, required_amount=Decimal("1"),
            monthly_saving_amount=Decimal("0"),
        )
    with pytest.raises(goal_service.GoalArchivedError):
        goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("1"))

    goal_service.unarchive_goal(db, goal.id)
    assert goal_service.update_monthly_target_achieved(db, goal.id, "2026-09", Decimal("1")) is not None


def test_list_goals_hides_archived_unless_asked_and_challenge_sync_skips_them(seeded_db):
    db = seeded_db["db"]
    keep = goal_service.create_goal(db, priority=1, name="A", target_age=None, required_amount=Decimal("1000"), monthly_saving_amount=Decimal("0"))
    old = goal_service.create_goal(db, priority=2, name="B", target_age=None, required_amount=Decimal("1000"), monthly_saving_amount=Decimal("0"))
    goal_service.archive_goal(db, old.id, release_funding=True, now=datetime(2026, 8, 5))

    assert [g.id for g in goal_service.list_goals(db)] == [keep.id]
    assert [g.id for g in goal_service.list_goals(db, include_archived=True)] == [keep.id, old.id]

    challenge = make_challenge(db, seeded_db["user"], target=Decimal("1000"))
    goal_service.archive_goal(db, challenge.id, release_funding=False, now=datetime(2026, 8, 5))
    challenge.manual_current_amount = Decimal("5000")
    db.commit()
    assert goal_service.sync_challenge_statuses(db, datetime(2026, 8, 6)) == []


@pytest.mark.parametrize(
    ("achieved_on", "archived_at", "required", "current", "expected"),
    [
        (None, None, Decimal("1000"), Decimal("1000"), True),  # 목표금액에 딱 닿음
        (None, None, Decimal("1000"), Decimal("1500"), True),
        (None, None, Decimal("1000"), Decimal("999"), False),  # 아직 못 닿음
        (date(2026, 6, 1), None, Decimal("1000"), Decimal("2000"), False),  # 이미 기록 — 날짜 유지
        (None, datetime(2026, 7, 1), Decimal("1000"), Decimal("2000"), False),  # 보관한 목표
        (None, None, None, Decimal("2000"), False),  # 목표금액 없음
        (None, None, Decimal("0"), Decimal("2000"), False),
    ],
)
def test_record_achievement_branches(achieved_on, archived_at, required, current, expected):
    """처음 닿은 날만 기록하고, 이미 기록·보관·목표금액 없음이면 건드리지 않는다(커밋 없음 — 순수 판정)."""
    goal = FinancialGoal(name="목표", required_amount=required, achieved_on=achieved_on, archived_at=archived_at)
    today = date(2026, 7, 15)

    assert goal_service.record_achievement(goal, current, today) is expected
    assert goal.achieved_on == (today if expected else achieved_on)


def test_record_achievement_keeps_date_when_amount_drops_again():
    goal = FinancialGoal(name="목표", required_amount=Decimal("1000"))
    assert goal_service.record_achievement(goal, Decimal("1000"), date(2026, 7, 1))
    assert not goal_service.record_achievement(goal, Decimal("500"), date(2026, 7, 2))
    assert goal.achieved_on == date(2026, 7, 1)


def test_compute_linked_monthly_achieved_counts_repaid_loan_principal(seeded_db):
    """월 달성액은 목표 잔액 합이 바뀐 만큼이다 — 목표 계좌에서 갚으면 이자만 줄고, 밖에서 갚으면 원금만큼 는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    inside = account_service.create_account(db, "목표통장", "checking", Decimal("5000000"))
    outside = account_service.create_account(db, "생활비통장", "checking", Decimal("5000000"))
    loan = loan_service.create_loan(
        db, "전세자금대출", Decimal("12000000"), Decimal("0"), None, None, Decimal("6"), None
    )
    goal = goal_service.create_goal(
        db,
        priority=1,
        name="내집마련",
        target_age=None,
        required_amount=Decimal("100000000"),
        monthly_saving_amount=Decimal("0"),
        target_date=date(2026, 10, 31),
        funding_sources=[{"type": "account", "id": inside.id}, {"type": "loan", "id": loan.id}],
        monthly_targets=[{"year_month": ym, "target_amount": Decimal("1")} for ym in ("2026-09", "2026-10")],
    )
    before = goal_progress_service.compute_current_amount(db, goal)
    for account, day in ((inside, date(2026, 9, 5)), (outside, date(2026, 10, 5))):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=seeded_db["rent"].id, type_="expense", amount=Decimal("1000000"),
            transaction_date=day, account_id=account.id, loan_id=loan.id,
        )

    result = _linked_monthly_achieved(db, goal, ["2026-09", "2026-10"])
    # 9월: 이자 60,000만 나감. 10월: 11,060,000 × 0.5% = 55,300을 뺀 원금 944,700
    assert result == {"2026-09": Decimal("-60000"), "2026-10": Decimal("944700")}
    assert goal_progress_service.compute_current_amount(db, goal) - before == sum(result.values())
