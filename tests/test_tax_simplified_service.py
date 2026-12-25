import uuid
from datetime import date
from decimal import Decimal as D

import pytest

from app.models.card import Card
from app.models.category import Category
from app.services import savings_product_service, tax_simplified_service, user_setting_service
from tests.factories import make_transaction, make_user

TODAY = date(2027, 1, 20)


@pytest.mark.parametrize(
    ("simplified", "app", "diff", "direction"),
    [
        (None, "100000", None, None),
        ("110000", "100000", "10000", "app_short"),
        ("109999", "100000", "9999", "match"),
        ("90001", "100000", "-9999", "match"),
        ("90000", "100000", "-10000", "app_over"),
    ],
)
def test_compare_boundaries(simplified, app, diff, direction):
    result = tax_simplified_service.compare(simplified and D(simplified), D(app))
    assert result == (diff and D(diff), direction)


def test_entries_round_trip_and_bad_values(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    partner = make_user(db)
    tax_simplified_service.set_entry(db, 2026, me.id, {"credit": D("1200000"), "medical": None}, me.id)
    entries = tax_simplified_service.get_entries(db, 2026, [me.id, partner.id])
    assert entries[me.id] == {"credit": D("1200000"), "debit_cash": None, "medical": None, "pension": None}
    assert all(v is None for v in entries[partner.id].values())
    # 다른 해는 따로
    assert tax_simplified_service.get_entries(db, 2025, [me.id])[me.id]["credit"] is None

    user_setting_service.set_shared_setting(db, f"tax_simplified:2026:{partner.id}", '{"credit": "-5", "pension": "x"}', me.id)
    assert all(v is None for v in tax_simplified_service.get_entries(db, 2026, [partner.id])[partner.id].values())
    user_setting_service.set_shared_setting(db, f"tax_simplified:2026:{partner.id}", "not json", me.id)
    assert all(v is None for v in tax_simplified_service.get_entries(db, 2026, [partner.id])[partner.id].values())


def test_set_entry_rejects_non_member(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    with pytest.raises(tax_simplified_service.TaxSimplifiedUserNotFoundError):
        tax_simplified_service.set_entry(db, 2026, uuid.uuid4(), {}, me.id)


def test_build_compares_each_field_with_app_estimates(seeded_db):
    db, me, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    partner = make_user(db)
    medical = Category(name="병원", type="variable", color="#ef4444", benchmark_group="healthcare", sort_order=0)
    savings = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    my_card = Card(name="내 신용카드", card_type="credit", owner_user_id=me.id)
    my_check = Card(name="내 체크카드", card_type="debit", owner_user_id=me.id)
    joint_card = Card(name="공동 카드", card_type="credit")
    db.add_all([medical, savings, my_card, my_check, joint_card])
    db.commit()
    pension = savings_product_service.create_product(
        db, "연금", D("0"), D("0"), "investment", owner_user_id=me.id, pension_type="pension"
    )

    def spend(category, amount, on=date(2026, 5, 1), **kw):
        make_transaction(db, me, category, amount, on, owner_user_id=me.id, **kw)

    spend(food, "1000000", card_id=my_card.id, payment_method="credit_card")
    spend(food, "300000", card_id=my_check.id, payment_method="debit_card")
    spend(rent, "900000", card_id=my_card.id, payment_method="credit_card")  # 공제 제외 카테고리
    spend(food, "200000", payment_method="cash")
    spend(medical, "150000", payment_method="cash")
    spend(food, "400000", card_id=joint_card.id, payment_method="credit_card")
    spend(food, "999999", date(2025, 12, 31), card_id=my_card.id, payment_method="credit_card")
    make_transaction(db, me, savings, "2000000", date(2026, 6, 1), savings_product_id=pension.id)

    tax_simplified_service.set_entry(
        db, 2026, me.id, {"credit": D("1250000"), "debit_cash": D("400000"), "medical": D("150000"), "pension": None}, me.id
    )
    result = tax_simplified_service.build(db, 2026, TODAY)
    assert (result["as_of"], result["unassigned_card_spent"]) == (date(2026, 12, 31), D("400000"))
    people = {p["user_id"]: p for p in result["people"]}
    mine = {item["key"]: item for item in people[me.id]["items"]}
    assert people[me.id]["entered"] is True
    assert (mine["credit"]["app"], mine["credit"]["diff"], mine["credit"]["direction"]) == (
        D("1000000"),
        D("250000"),
        "app_short",
    )
    # 체크카드 + 현금·이체(최대치) — 병원비 현금도 들어간다
    assert (mine["debit_cash"]["app"], mine["debit_cash"]["direction"]) == (D("650000"), "app_over")
    assert (mine["medical"]["app"], mine["medical"]["direction"]) == (D("150000"), "match")
    assert (mine["pension"]["app"], mine["pension"]["simplified"], mine["pension"]["direction"]) == (
        D("2000000"),
        None,
        None,
    )
    # 명의 카드별 공제 대상 사용액(제외 카테고리 빼고), 많이 쓴 카드부터
    assert [(c["name"], c["spent"]) for c in people[me.id]["cards"]] == [
        ("내 신용카드", D("1000000")),
        ("내 체크카드", D("300000")),
    ]
    assert people[partner.id]["entered"] is False
    assert people[partner.id]["cards"] == []
