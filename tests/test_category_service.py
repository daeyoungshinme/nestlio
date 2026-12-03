from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.services import annual_plan_service, category_service, recurring_service
from tests.factories import make_transaction


def test_create_and_update_category(db_session):
    category = category_service.create_category(db_session, "외식비", "variable", "#f97316")

    updated = category_service.update_category(db_session, category.id, "외식/배달비", "variable", "#fb923c")

    assert updated.name == "외식/배달비"
    assert updated.color == "#fb923c"


def _to_income(db, category):
    return category_service.update_category(db, category.id, "바꾼 이름", "variable", "#fb923c", "income")


def _use_in_transaction(seeded):
    make_transaction(seeded["db"], seeded["user"], seeded["food"])


def _use_in_recurring(seeded):
    recurring_service.create_recurring(
        seeded["db"], name="구독", category_id=seeded["food"].id, amount=Decimal("10000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=seeded["user"].id,
    )


def _use_in_plan(seeded):
    annual_plan_service.upsert_item(
        seeded["db"], None, 2026, "variable", None, "식비", seeded["food"].id, 0, seeded["user"].id, "2026-01", "2026-12"
    )


@pytest.mark.parametrize("use", [_use_in_transaction, _use_in_recurring, _use_in_plan])
def test_kind_of_category_in_use_cannot_change(seeded_db, use):
    """바꾸면 지난 거래는 수정 400, 반복거래는 매일 자동 생성이 실패한다."""
    db, food = seeded_db["db"], seeded_db["food"]
    use(seeded_db)

    with pytest.raises(category_service.CategoryKindInUseError):
        _to_income(db, food)

    db.refresh(food)
    assert (food.name, food.kind) == ("식비", "expense")
    # 종류가 그대로면 이름·구분은 쓰는 중에도 바꿀 수 있다.
    assert category_service.update_category(db, food.id, "장보기", "fixed", "#fb923c", "expense").name == "장보기"


def test_kind_of_unused_category_can_change(seeded_db):
    assert _to_income(seeded_db["db"], seeded_db["food"]).kind == "income"


def test_savings_category_cannot_become_income(seeded_db):
    db = seeded_db["db"]
    savings = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    db.add(savings)
    db.commit()

    with pytest.raises(category_service.CategoryKindInUseError):
        _to_income(db, savings)


def test_deactivate_category_excluded_by_default_but_visible_with_active_only_false(db_session):
    category = category_service.create_category(db_session, "임시카테고리", "variable", "#94a3b8")

    category_service.deactivate_category(db_session, category.id)

    active = category_service.list_categories(db_session, active_only=True)
    assert all(c.id != category.id for c in active)

    everything = category_service.list_categories(db_session, active_only=False)
    assert any(c.id == category.id for c in everything)
