"""의료비 세액공제 점검(medical_credit_service) — 순수 계산과 낸 사람별 집계."""

from datetime import date
from decimal import Decimal

import pytest

from app.constants.medical_credit import MEDICAL_CREDIT_RULES
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.services import card_deduction_service, medical_credit_service
from tests.factories import make_transaction, make_user

D = Decimal
RULE = MEDICAL_CREDIT_RULES[2026]
TODAY = date(2026, 12, 13)


@pytest.mark.parametrize(
    "own,family,remaining,refund",
    [
        # 총급여 5천만원 → 문턱 150만원
        ("1000000", "0", "500000", "0"),
        ("0", "1500000", "0", "0"),
        # 가족 200만 → 50만 × 16.5%
        ("0", "2000000", "0", "82500"),
        # 가족 100만으로 문턱을 채우고 모자란 50만은 본인 100만에서 뺀다 → 50만 × 16.5%
        ("1000000", "1000000", "0", "82500"),
        # 가족은 문턱을 넘은 700만까지만, 본인은 한도 없음
        ("0", "20000000", "0", "1155000"),
        ("20000000", "0", "0", "3052500"),
        ("10000000", "20000000", "0", "2805000"),
        ("-5000", "-5000", "1500000", "0"),
    ],
)
def test_estimate(own, family, remaining, refund):
    result = medical_credit_service.estimate(RULE, D("50000000"), D(own), D(family))
    assert (result.threshold, result.remaining_to_threshold, result.refund) == (D("1500000"), D(remaining), D(refund))


@pytest.mark.parametrize(
    "name,group,expected",
    [
        ("의료", "healthcare", True),
        ("병원/약국", None, True),
        ("건강", "healthcare", True),
        ("헬스장", "healthcare", False),
        ("의료보험", "insurance", False),
        ("식비", "food", False),
    ],
)
def test_is_medical_category(name, group, expected):
    assert medical_credit_service.is_medical_category(name, group) is expected


def test_build_groups_by_payer(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    medical = Category(name="의료", type="variable", color="#ef4444", benchmark_group="healthcare", sort_order=0)
    gym = Category(name="헬스장", type="variable", color="#ef4444", benchmark_group="healthcare", sort_order=0)
    my_account = Account(name="내 통장", account_type="bank", owner_user_id=me.id)
    joint = Account(name="공동 통장", account_type="bank")
    db.add_all([medical, gym, my_account, joint])
    db.flush()
    her_card = Card(name="배우자 카드", card_type="credit", owner_user_id=partner.id, payment_account_id=my_account.id)
    db.add(her_card)
    db.commit()
    card_deduction_service.set_profiles(db, [(me.id, D("50000000"), 0)], me.id)

    def pay(amount, owner, on=date(2026, 5, 1), category=medical, **kw):
        make_transaction(db, me, category, amount, on, owner_user_id=owner and owner.id, **kw)

    pay("1000000", me, account_id=my_account.id)
    pay("800000", partner, account_id=my_account.id)  # 내가 낸 배우자 병원비
    pay("300000", me, card_id=her_card.id)  # 결제계좌가 내 것이어도 카드 명의자가 낸 것
    pay("200000", partner)  # 계좌·카드 없음 → 쓴 사람
    pay("70000", None)
    pay("50000", me, account_id=joint.id)
    pay("999999", me, date(2025, 12, 31))
    pay("999999", me, date(2026, 12, 20))
    pay("500000", me, category=gym)

    result = medical_credit_service.build(db, 2026, TODAY)
    people = {p["user_id"]: p for p in result["people"]}
    assert (people[me.id]["own_paid"], people[me.id]["family_paid"]) == (D("1000000"), D("800000"))
    assert people[me.id]["estimate"].refund == D("49500")  # (180만 − 150만) × 16.5%
    assert (people[partner.id]["own_paid"], people[partner.id]["family_paid"]) == (D("200000"), D("300000"))
    assert people[partner.id]["estimate"] is None  # 총급여 미입력
    assert result["unassigned"] == D("120000")
    assert result["categories"] == [{"category_name": "의료", "amount": D("2420000")}]
    assert medical_credit_service.build(db, 2025, TODAY)["can_still_pay"] is False


def test_unregistered_year_has_no_estimate(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    card_deduction_service.set_profiles(db, [(me.id, D("50000000"), 0)], me.id)
    result = medical_credit_service.build(db, 2035, TODAY)
    assert (result["rule_registered"], result["categories"], result["unassigned"]) == (False, [], D("0"))
    assert all(p["estimate"] is None for p in result["people"])
