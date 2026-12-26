import uuid
from datetime import date
from decimal import Decimal
from functools import partial

import pytest

from app.services import (
    account_service,
    account_structure_service,
    allowance_service,
    card_service,
    cashflow_plan_service,
    savings_product_service,
)
from app.services.account_structure_service import Member
from tests.factories import make_transaction
from tests.factories import make_user as _make_user

make_spouse = partial(_make_user, email="spouse2@example.com", display_name="Spouse 2")
YM = "2026-08"
D = Decimal


def _plan(db, user, section, amount, owner=None, name="항목"):
    cashflow_plan_service.upsert_item(db, None, section, owner, name, D(amount), 0, YM, user.id)


def _member(name, income, allowance="0"):
    return Member(uuid.uuid4(), name, D(income), D(allowance))


# --- compute (순수 계산) ---


def test_compute_splits_shared_pools_by_income_ratio():
    a, b = _member("A", "4000000", "300000"), _member("B", "3000000", "200000")

    dist = account_structure_service.compute(
        members=[a, b], basis="plan", shared_income=D("0"), fixed=D("1400000"), living=D("1050000"), savings=D("700000")
    )

    ma, mb = dist.members
    assert (ma.fixed, mb.fixed) == (D("800000"), D("600000"))
    assert (ma.living, mb.living) == (D("600000"), D("450000"))
    assert (ma.savings, mb.savings) == (D("400000"), D("300000"))
    assert (ma.ratio_pct, mb.ratio_pct) == (57.1, 42.9)
    assert ma.remaining == D("4000000") - D("1800000") - D("300000")
    assert mb.remaining == D("3000000") - D("1350000") - D("200000")


def test_compute_rounding_remainder_is_absorbed_so_totals_match():
    # 50000.5씩 — 둘 다 반올림하면 1원이 넘친다. 차액은 수입이 큰 쪽(동률이면 앞사람)이 맡는다.
    a, b = _member("A", "1000000"), _member("B", "1000000")

    dist = account_structure_service.compute(
        members=[a, b], basis="plan", shared_income=D("0"), fixed=D("100001"), living=D("0"), savings=D("0")
    )

    assert sum((m.fixed for m in dist.members), D("0")) == D("100001")
    assert abs(dist.members[0].fixed - dist.members[1].fixed) == 1


def test_compute_shared_income_fills_pools_first_proportionally():
    a, b = _member("A", "1000000"), _member("B", "1000000")

    dist = account_structure_service.compute(
        members=[a, b], basis="plan", shared_income=D("300000"), fixed=D("600000"), living=D("300000"), savings=D("0")
    )

    assert (dist.fixed, dist.living, dist.savings) == (D("400000"), D("200000"), D("0"))
    assert [m.shared_total for m in dist.members] == [D("300000"), D("300000")]


def test_compute_shared_income_covering_everything_leaves_nothing_to_split():
    a, b = _member("A", "1000000"), _member("B", "1000000")

    dist = account_structure_service.compute(
        members=[a, b], basis="plan", shared_income=D("5000000"), fixed=D("600000"), living=D("0"), savings=D("0")
    )

    assert all(m.shared_total == 0 for m in dist.members)


def test_compute_equal_basis_splits_in_half_and_flags_shortfall():
    a, b = _member("A", "0"), _member("B", "0")

    dist = account_structure_service.compute(
        members=[a, b], basis="equal", shared_income=D("0"), fixed=D("1000000"), living=D("0"), savings=D("0")
    )

    assert [m.fixed for m in dist.members] == [D("500000"), D("500000")]
    assert [m.ratio_pct for m in dist.members] == [50.0, 50.0]
    assert all(m.remaining == D("-500000") for m in dist.members)


def test_compute_single_member_takes_everything():
    a = _member("A", "3000000", "100000")

    dist = account_structure_service.compute(
        members=[a], basis="plan", shared_income=D("0"), fixed=D("1000000"), living=D("500000"), savings=D("0")
    )

    assert dist.members[0].shared_total == D("1500000")
    assert dist.members[0].ratio_pct == 100.0


# --- build (조회) ---


def test_build_uses_income_plan_and_allowance(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = make_spouse(db)
    _plan(db, user, "income", "4000000", owner=user.id)
    _plan(db, user, "income", "3000000", owner=spouse.id)
    _plan(db, user, "fixed", "700000")
    _plan(db, user, "variable", "500000")
    _plan(db, user, "irregular", "200000")
    savings_product_service.create_product(db, "적금", D("0"), D("700000"))
    allowance_service.set_allowances(db, {user.id: D("300000")}, user.id, today=date(2026, 1, 1))

    out = account_structure_service.build(db, YM)

    assert out["basis"] == "plan"
    assert out["shared"] == {
        "fixed": D("700000"),
        "living": D("700000"),
        "savings": D("700000"),
        "shared_income": D("0"),
    }
    me, partner = out["members"]  # 이름순: Spouse 1, Spouse 2
    assert me["user_id"] == user.id
    assert me["shared_total"] == D("1200000")
    assert partner["shared_total"] == D("900000")
    assert me["allowance"] == D("300000")
    assert me["remaining"] == D("4000000") - D("1200000") - D("300000")
    assert out["notes"] == []


def test_build_falls_back_to_recent_income_average_then_equal(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    spouse = make_spouse(db)
    _plan(db, user, "fixed", "900000")

    equal = account_structure_service.build(db, YM)
    assert equal["basis"] == "equal"
    assert [m["shared_total"] for m in equal["members"]] == [D("450000"), D("450000")]

    # 직전 3개월(5~7월) 실제 수입 — 이번 달(8월) 수입은 세지 않는다
    make_transaction(db, user, salary, "6000000", date(2026, 7, 25), type_="income", owner_user_id=user.id)
    make_transaction(db, spouse, salary, "3000000", date(2026, 6, 25), type_="income", owner_user_id=spouse.id)
    make_transaction(db, spouse, salary, "9000000", date(2026, 8, 25), type_="income", owner_user_id=spouse.id)

    recent = account_structure_service.build(db, YM)
    assert recent["basis"] == "recent_average"
    assert [m["income"] for m in recent["members"]] == [D("2000000"), D("1000000")]
    assert [m["shared_total"] for m in recent["members"]] == [D("600000"), D("300000")]


def test_build_shared_income_without_owner_reduces_shared_need(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _plan(db, user, "income", "3000000", owner=user.id)
    _plan(db, user, "income", "200000", name="이자")
    _plan(db, user, "fixed", "1000000")

    out = account_structure_service.build(db, YM)

    assert out["shared"]["shared_income"] == D("200000")
    assert out["members"][0]["shared_total"] == D("800000")


def test_build_notes_allowance_in_plan_and_empty_plan(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    empty = account_structure_service.build(db, YM)
    assert any("계획이 비어" in n for n in empty["notes"])

    _plan(db, user, "variable", "300000", name="남편 용돈")
    noted = account_structure_service.build(db, YM)
    assert any("용돈" in n for n in noted["notes"])


def test_build_slots_status(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = make_spouse(db)
    allowance_service.set_allowances(db, {user.id: D("300000")}, user.id, today=date(2026, 1, 1))
    account_service.create_account(db, "내 월급", "bank", D("0"), user.id, "salary")
    account_service.create_account(db, "내 부수입", "bank", D("0"), user.id, "salary")
    account_service.create_account(db, "고정비1", "bank", D("0"), None, "fixed")
    account_service.create_account(db, "고정비2", "bank", D("0"), spouse.id, "fixed")
    living = account_service.create_account(db, "생활비", "bank", D("0"), None, "living")
    account_service.create_account(db, "배우자 월급", "bank", D("0"), spouse.id, "other")

    slots = {(s["role"], s["owner_user_id"]): s for s in account_structure_service.build(db, YM)["slots"]}

    assert slots[("salary", user.id)]["status"] == "ok"  # 월급통장은 여럿이어도 ok
    assert slots[("allowance", user.id)]["status"] == "missing"
    assert slots[("salary", spouse.id)]["status"] == "missing"
    assert slots[("allowance", spouse.id)]["status"] == "optional"  # 용돈을 정하지 않음
    assert slots[("fixed", None)]["status"] == "duplicate"
    assert slots[("living", None)]["status"] == "ok"
    assert slots[("living", None)]["hint"] is not None

    card_service.create_card(db, "생활비카드", "debit", payment_account_id=living.id)
    slots = {(s["role"], s["owner_user_id"]): s for s in account_structure_service.build(db, YM)["slots"]}
    assert slots[("living", None)]["hint"] is None


def test_build_emergency_fund_gap(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    assert account_structure_service.build(db, YM)["emergency_fund"] is None

    savings_product_service.create_product(db, "비상금", D("1000000"), D("0"), product_type="emergency_fund")
    for month in (5, 6, 7):
        make_transaction(db, user, rent, "1000000", date(2026, month, 1))

    gap = account_structure_service.build(db, YM)["emergency_fund"]
    assert gap == {"balance": D("1000000"), "target": D("6000000"), "target_months": 6, "shortfall": D("5000000")}


@pytest.mark.parametrize("ym", ["2026-01", "2026-12"])
def test_build_handles_year_boundaries(seeded_db, ym):
    assert account_structure_service.build(seeded_db["db"], ym)["year_month"] == ym


def test_split_without_weights_returns_nothing():
    assert account_structure_service._split(Decimal("1000"), []) == []


def test_split_with_zero_weights_divides_evenly_and_keeps_the_total():
    """수입 근거가 모두 0원이면 똑같이 나누고, 반올림 차액은 앞사람이 맡아 합계가 정확히 맞는다."""
    parts = account_structure_service._split(Decimal("1001"), [Decimal("0"), Decimal("0")])
    assert parts == [Decimal("501"), Decimal("500")]
    assert sum(parts) == Decimal("1001")
