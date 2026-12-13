"""청약저축·전세대출 소득공제 점검(housing_deduction_service) — 순수 계산과 명의자별 집계."""

from datetime import date
from decimal import Decimal

import pytest

from app.constants.housing_deduction import HOUSING_DEDUCTION_RULES
from app.models.category import Category
from app.services import card_deduction_service, housing_deduction_service, loan_service, savings_product_service
from tests.factories import make_transaction, make_user

D = Decimal
RULE = HOUSING_DEDUCTION_RULES[2026]
TODAY = date(2026, 12, 12)


@pytest.mark.parametrize(
    "salary,subscription,jeonse,eligible,deduction,room,extra",
    [
        # 청약 120만 × 40% = 48만, 300만까지 180만 더 넣으면 72만 더
        ("50000000", "1200000", "0", True, "480000", "1800000", "720000"),
        # 청약은 300만까지만 인정
        ("70000000", "5000000", "0", True, "1200000", "0", "0"),
        # 총급여 7천만원을 넘으면 청약은 0, 전세대출은 그대로
        ("70000001", "3000000", "2000000", False, "800000", "0", "0"),
        # 합산 400만: 전세 900만 × 40% = 360만 → 청약은 100만만 더 넣어도 한도가 찬다
        ("50000000", "0", "9000000", True, "3600000", "1000000", "400000"),
        ("50000000", "3000000", "9000000", True, "4000000", "0", "0"),
        # 총급여를 모르면 되는 것으로 보고 계산한다
        ("0", "3000000", "0", None, "1200000", "0", "0"),
        # 환불이 더 큰 해도 음수가 되지 않는다
        ("50000000", "-1000", "-1000", True, "0", "3000000", "1200000"),
    ],
)
def test_estimate(salary, subscription, jeonse, eligible, deduction, room, extra):
    result = housing_deduction_service.estimate(RULE, D(salary), D(subscription), D(jeonse))
    assert result.subscription_eligible is eligible
    assert (result.deduction, result.subscription_room, result.extra_deduction) == (D(deduction), D(room), D(extra))
    assert result.limit == D("4000000")


def test_extra_never_passes_the_combined_limit():
    result = housing_deduction_service.estimate(RULE, D("50000000"), D("0"), D("9999999"))
    assert result.deduction + result.extra_deduction == result.limit


def _loan(db, owner, is_jeonse=True):
    return loan_service.create_loan(
        db, "전세대출", D("100000000"), D("0"), None, None, D("3"), None, owner and owner.id, is_jeonse=is_jeonse
    )


def _subscription(db, owner, **kw):
    return savings_product_service.create_product(
        db, "청약", D("0"), D("0"), "savings", owner_user_id=owner and owner.id, is_housing_subscription=True, **kw
    )


def test_build_groups_by_holder(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    savings = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    housing = Category(name="대출상환", type="fixed", color="#111111", sort_order=0)
    db.add_all([savings, housing])
    db.commit()
    partner = make_user(db)
    card_deduction_service.set_profiles(db, [(me.id, D("50000000"), 0)], me.id)
    mine, shared = _subscription(db, me), _subscription(db, None)
    jeonse, theirs, credit = _loan(db, me), _loan(db, partner), _loan(db, me, is_jeonse=False)

    def save(product, amount, on=date(2026, 5, 1)):
        make_transaction(db, me, savings, amount, on, savings_product_id=product.id)

    def repay(loan, amount, on=date(2026, 5, 1)):
        make_transaction(db, me, housing, amount, on, loan_id=loan.id)

    save(mine, "1000000")
    save(mine, "200000", date(2025, 12, 31))  # 지난해
    save(mine, "300000", date(2026, 12, 20))  # 아직 안 온 날
    save(shared, "100000")
    repay(jeonse, "2000000")
    repay(theirs, "500000")  # 기록은 내가 했어도 명의자 몫
    repay(credit, "9000000")
    loan_service.deactivate_loan(db, jeonse.id)  # 올해 갚은 돈은 남는다

    result = housing_deduction_service.build(db, 2026, TODAY)
    people = {p["user_id"]: p for p in result["people"]}
    assert (people[me.id]["subscription_paid"], people[me.id]["jeonse_repaid"]) == (D("1000000"), D("2000000"))
    assert people[me.id]["estimate"].deduction == D("1200000")
    assert people[partner.id]["jeonse_repaid"] == D("500000")
    assert people[partner.id]["estimate"].subscription_eligible is None
    assert (result["unassigned"], result["has_subscription"], result["has_jeonse"]) == (D("100000"), True, True)

    last_year = housing_deduction_service.build(db, 2025, TODAY)
    assert {p["user_id"]: p["subscription_paid"] for p in last_year["people"]}[me.id] == D("200000")
    assert last_year["can_still_pay"] is False


def test_unregistered_year_has_no_estimate(seeded_db):
    result = housing_deduction_service.build(seeded_db["db"], 2035, TODAY)
    assert (result["rule_registered"], result["has_subscription"], result["has_jeonse"]) == (False, False, False)
    assert all(p["estimate"] is None for p in result["people"])


def test_housing_flag_only_on_plain_savings(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    assert _subscription(db, me).is_housing_subscription is True
    assert _subscription(db, me, pension_type="pension").is_housing_subscription is False
    product = _subscription(db, me)
    updated = savings_product_service.update_product(
        db, product.id, "펀드", None, D("0"), "investment", is_housing_subscription=True
    )
    assert updated.is_housing_subscription is False
