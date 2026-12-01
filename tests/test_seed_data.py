"""scripts/seed_data.py 스모크 — 이 스크립트는 `dev.sh migrate`로 운영 DB에서만 돈다. 모델이 바뀌어 깨져도 그때서야
드러나지 않게 테스트 DB에서 돌려 보고, 다시 돌려도 행이 늘지 않는지(멱등) 본다."""
import importlib
from pathlib import Path

import pytest

from app.models.annual_plan_item import AnnualPlanItem
from app.models.category import Category
from app.models.savings_product import SavingsProduct

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


@pytest.fixture
def seed_data(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("seed_data")


def _counts(db):
    return tuple(db.query(model).count() for model in (Category, AnnualPlanItem, SavingsProduct))


def _seed(seed_data, db):
    seed_data.seed_categories(db)
    seed_data.seed_annual_plan_items(db, "2026-07")
    seed_data.seed_savings_products(db)


def test_seed_runs_on_empty_db_and_is_idempotent(seed_data, db_session, capsys):
    _seed(seed_data, db_session)
    first = _counts(db_session)
    assert first == (
        len(seed_data.DEFAULT_CATEGORIES),
        len(seed_data.DEFAULT_ANNUAL_PLAN_ITEMS),
        len(seed_data.DEFAULT_SAVINGS_PRODUCTS),
    )

    _seed(seed_data, db_session)
    assert _counts(db_session) == first
    capsys.readouterr()  # 시드 진행 출력은 버린다


def test_seed_tags_plan_items_with_default_categories(seed_data, db_session, capsys):
    _seed(seed_data, db_session)
    capsys.readouterr()

    eating_out = db_session.query(AnnualPlanItem).filter(AnnualPlanItem.name == "외식비").one()
    assert eating_out.category.name == "식비"
    assert [t.year_month for t in eating_out.monthly_targets] == ["2026-07"]
