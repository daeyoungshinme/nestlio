"""연말정산 카드 공제 점검(card_deduction_service) — 순수 계산과 카드 명의자별 집계."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.constants.card_deduction import CARD_DEDUCTION_RULES
from app.models.category import Category
from app.models.user_setting import UserSetting
from app.services import card_deduction_service, card_service
from tests.factories import make_transaction, make_user

RULE = CARD_DEDUCTION_RULES[2026]
TODAY = date(2026, 12, 3)


def _estimate(salary, credit, debit, children=0):
    return card_deduction_service.estimate(RULE, Decimal(salary), children, Decimal(credit), Decimal(debit))


def test_threshold_is_filled_by_credit_first():
    """총급여 5천만(문턱 1,250만), 신용 1,000만 + 체크 400만 → 체크 150만 x 30% = 45만."""
    result = _estimate("50000000", "10000000", "4000000")
    assert result.threshold == Decimal("12500000")
    assert result.deduction == Decimal("450000")
    assert (result.next_method, result.credit_room) == ("credit", Decimal("2500000"))


def test_below_threshold_has_no_deduction():
    result = _estimate("50000000", "3000000", "4000000")
    assert result.deduction == 0
    assert result.remaining_to_threshold == Decimal("5500000")


def test_credit_while_below_threshold_is_worth_the_same_as_debit():
    """안내 문구의 근거 — 신용 누계가 문턱보다 작으면 다음 100만원은 어느 쪽이든 공제액이 같고, 넘으면 체크가 유리하다."""
    assert _estimate("50000000", "11000000", "4000000").deduction == _estimate("50000000", "10000000", "5000000").deduction
    above_credit = _estimate("50000000", "14000000", "4000000")
    above_debit = _estimate("50000000", "13000000", "5000000")
    assert above_credit.deduction < above_debit.deduction
    assert above_credit.next_method == "debit"


@pytest.mark.parametrize(
    ("salary", "children", "limit"),
    [
        ("70000000", 0, "3000000"),
        ("70000000", 1, "3500000"),
        ("70000000", 3, "4000000"),
        ("70000001", 0, "2500000"),
        ("70000001", 1, "2750000"),
        ("70000001", 2, "3000000"),
    ],
)
def test_limit_by_salary_and_children(salary, children, limit):
    result = _estimate(salary, "0", "90000000", children)
    assert result.limit == result.deduction == Decimal(limit)
    assert result.next_method == "any"


@pytest.mark.parametrize(
    ("name", "group", "is_debt", "excluded"),
    [
        ("식비", "food", False, False),
        ("교육", "education", False, False),
        ("교통비", "transport", False, False),
        ("자동차세/보험료", None, False, True),
        ("관리비", None, False, True),
        ("휴대폰", "communication", False, True),
        ("세금", None, False, True),
        ("대출상환", None, True, True),
    ],
)
def test_excluded_categories(name, group, is_debt, excluded):
    assert card_deduction_service.is_excluded_category(name, group, is_debt) is excluded


def test_build_groups_by_card_holder_not_spender(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    spouse = make_user(db)
    mine = card_service.create_card(db, "내 신용", "credit", None, owner_user_id=user.id)
    nobody = card_service.create_card(db, "명의 없음", "debit", None)
    savings = Category(name="저축", kind="expense", type="fixed", is_savings=True)
    insurance = Category(name="보험료", kind="expense", type="fixed")
    db.add_all([savings, insurance])
    db.commit()

    def add(category, amount, day=date(2026, 5, 1), **kw):
        make_transaction(db, user, category, amount, day, **kw)

    add(food, "1000", card_id=mine.id, owner_user_id=spouse.id)  # 배우자가 썼어도 내 카드
    add(food, "20", payment_method="debit_card", owner_user_id=spouse.id)  # 카드 미등록 → 쓴 사람
    add(food, "300", payment_method="cash", owner_user_id=spouse.id)
    add(food, "7", card_id=nobody.id, owner_user_id=user.id)  # 명의자 없는 카드는 쓴 사람으로 넘기지 않는다
    add(insurance, "50", card_id=mine.id)
    add(rent, "9000", payment_method="transfer", owner_user_id=user.id)  # 카드가 아닌 제외 항목은 표시도 안 함
    add(savings, "8000", payment_method="debit_card", owner_user_id=user.id)
    add(food, "4000", date(2025, 12, 31), card_id=mine.id)
    add(food, "4000", date(2026, 12, 4), card_id=mine.id)  # 오늘 이후

    card_deduction_service.set_profiles(db, [(user.id, Decimal("2000"), 0)], user.id)
    result = card_deduction_service.build(db, 2026, TODAY)

    people = {p["user_id"]: p for p in result["people"]}
    assert result["as_of"] == TODAY
    me = people[user.id]
    assert (me["usage"]["credit"], me["usage"]["debit"], me["usage"]["cash"]) == (1000, 0, 0)
    assert me["usage"]["excluded"] == [{"category_name": "보험료", "amount": Decimal("50")}]
    assert me["estimate"].deduction == Decimal("75")  # (1000 - 500) x 15%
    partner = people[spouse.id]
    assert (partner["usage"]["credit"], partner["usage"]["debit"], partner["usage"]["cash"]) == (0, 20, 300)
    assert partner["estimate"] is None  # 총급여 미입력
    assert result["unassigned"]["debit"] == 7


def test_unregistered_year_shows_usage_without_estimate(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    card_deduction_service.set_profiles(db, [(user.id, Decimal("1000"), 1)], user.id)
    make_transaction(db, user, food, "900", date(2025, 12, 31), payment_method="credit_card", owner_user_id=user.id)

    result = card_deduction_service.build(db, 2025, TODAY)

    assert result["rule_registered"] is False
    assert result["as_of"] == date(2025, 12, 31)
    [person] = result["people"]
    assert person["usage"]["credit"] == 900
    assert person["estimate"] is None


def test_set_profiles_rejects_non_member_without_partial_save(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with pytest.raises(card_deduction_service.CardDeductionUserNotFoundError):
        card_deduction_service.set_profiles(db, [(user.id, Decimal("1"), 1), (uuid.uuid4(), Decimal("1"), 0)], user.id)
    assert card_deduction_service.list_profiles(db)[0]["salary"] == 0


def test_corrupted_profile_falls_back_to_zero(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    db.add(UserSetting(user_id=user.id, key=f"card_deduction_salary:{user.id}", value="NaN"))
    db.add(UserSetting(user_id=user.id, key=f"card_deduction_children:{user.id}", value="-1"))
    db.commit()
    [profile] = card_deduction_service.list_profiles(db)
    assert (profile["salary"], profile["children"]) == (0, 0)
