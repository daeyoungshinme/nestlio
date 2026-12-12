"""연금저축·IRP 세액공제 점검(pension_credit_service) — 순수 계산과 상품 명의자별 집계."""

from datetime import date
from decimal import Decimal

import pytest

from app.constants.pension_credit import PENSION_CREDIT_RULES
from app.models.category import Category
from app.services import card_deduction_service, pension_credit_service, savings_product_service
from tests.factories import make_transaction, make_user

D = Decimal
RULE = PENSION_CREDIT_RULES[2026]
TODAY = date(2026, 12, 12)


@pytest.mark.parametrize(
    "salary,pension,irp,credited,room,pension_room,refund,extra",
    [
        # 400만 × 16.5% = 66만, 남은 500만 × 16.5% = 82.5만. 연금저축은 200만까지만 더
        ("55000000", "4000000", "0", "4000000", "5000000", "2000000", "660000", "825000"),
        ("55000001", "4000000", "0", "4000000", "5000000", "2000000", "528000", "660000"),
        # 연금저축 800만은 600만까지만 인정
        ("50000000", "8000000", "0", "6000000", "3000000", "0", "990000", "495000"),
        ("50000000", "6000000", "3000000", "9000000", "0", "0", "1485000", "0"),
        # IRP만으로도 900만을 채울 수 있고, IRP가 많으면 연금저축 여유도 합산 한도까지만
        ("50000000", "0", "9500000", "9000000", "0", "0", "1485000", "0"),
        ("50000000", "0", "8000000", "8000000", "1000000", "1000000", "1320000", "165000"),
    ],
)
def test_estimate(salary, pension, irp, credited, room, pension_room, refund, extra):
    result = pension_credit_service.estimate(RULE, D(salary), D(pension), D(irp))
    assert (result.credited, result.room, result.pension_room) == (D(credited), D(room), D(pension_room))
    assert (result.refund, result.extra_refund) == (D(refund), D(extra))


def test_estimate_without_salary_still_shows_room():
    result = pension_credit_service.estimate(RULE, D("0"), D("1000000"), D("0"))
    assert (result.room, result.refund, result.extra_refund) == (D("8000000"), None, None)


def _product(db, owner, pension_type):
    return savings_product_service.create_product(
        db, "연금", D("0"), D("0"), "investment", owner_user_id=owner and owner.id, pension_type=pension_type
    )


def test_build_groups_by_product_owner(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    db.add(category)
    db.commit()
    partner = make_user(db)
    card_deduction_service.set_profiles(db, [(me.id, D("50000000"), 0)], me.id)
    mine, irp, theirs = _product(db, me, "pension"), _product(db, me, "irp"), _product(db, partner, "pension")
    shared, plain = _product(db, None, "pension"), _product(db, me, None)

    def pay(product, amount, on=date(2026, 5, 1)):
        make_transaction(db, me, category, amount, on, savings_product_id=product.id)

    pay(mine, "3000000")
    pay(mine, "700000", date(2025, 12, 31))  # 지난해
    pay(mine, "500000", date(2026, 12, 20))  # 아직 안 온 날
    pay(irp, "1000000")
    pay(theirs, "2000000")  # 기록은 내가 했어도 명의자 몫
    pay(shared, "300000")
    pay(plain, "9000000")
    savings_product_service.deactivate_product(db, irp.id)  # 올해 넣은 돈은 남는다

    result = pension_credit_service.build(db, 2026, TODAY)
    people = {p["user_id"]: p for p in result["people"]}
    assert (people[me.id]["pension_paid"], people[me.id]["irp_paid"]) == (D("3000000"), D("1000000"))
    assert people[me.id]["estimate"].refund == D("660000")
    assert people[partner.id]["pension_paid"] == D("2000000")
    assert people[partner.id]["estimate"].refund is None
    assert (result["unassigned"], result["has_products"], result["can_still_pay"]) == (D("300000"), True, True)

    last_year = pension_credit_service.build(db, 2025, TODAY)
    assert {p["user_id"]: p["pension_paid"] for p in last_year["people"]}[me.id] == D("700000")
    assert last_year["can_still_pay"] is False


def test_unregistered_year_has_no_estimate(seeded_db):
    result = pension_credit_service.build(seeded_db["db"], 2035, TODAY)
    assert result["rule_registered"] is False
    assert (result["has_products"], result["unassigned"]) == (False, D("0"))
    assert all(p["estimate"] is None for p in result["people"])


def test_pension_type_is_cleared_for_other_product_types(seeded_db):
    db = seeded_db["db"]
    product = _product(db, seeded_db["user"], "irp")
    updated = savings_product_service.update_product(
        db, product.id, "비상금", None, D("0"), "emergency_fund", pension_type="irp"
    )
    assert updated.pension_type is None
