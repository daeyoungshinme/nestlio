import uuid
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.category import Category
from app.services import (
    growlio_push_service,
    savings_product_growlio_service,
    savings_product_plan_service,
    savings_product_service,
    transaction_service,
)
from app.services.growlio_client import GrowlioNotConfiguredError, GrowlioSyncError
from tests.factories import make_user

_OWNER_ID = uuid.uuid4()


@pytest.fixture(autouse=True)
def _owner_user(db_session):
    make_user(db_session, "owner@example.com", "소유자", id=_OWNER_ID)


def _add_savings_category(db):
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def test_create_product_defaults_to_savings_type(db_session):
    product = savings_product_service.create_product(
        db_session, "적금", Decimal("100000"), Decimal("50000")
    )

    assert product.product_type == "savings"
    assert product.owner_user_id is None


def test_create_and_update_product_owner_user_id(db_session):
    product = savings_product_service.create_product(
        db_session, "적금", Decimal("100000"), Decimal("50000"), owner_user_id=_OWNER_ID
    )

    assert product.owner_user_id == _OWNER_ID

    updated = savings_product_service.update_product(
        db_session, product.id, "적금", Decimal("100000"), Decimal("50000"), "savings", owner_user_id=None
    )

    assert updated.owner_user_id is None


def test_create_product_with_explicit_investment_type(db_session):
    product = savings_product_service.create_product(
        db_session, "펀드", Decimal("0"), Decimal("0"), product_type="investment"
    )

    assert product.product_type == "investment"


def test_create_product_with_principal_computes_return_rate(db_session):
    product = savings_product_service.create_product(
        db_session,
        "펀드",
        Decimal("1200000"),
        Decimal("0"),
        product_type="investment",
        principal_amount=Decimal("1000000"),
    )

    assert product.principal_amount == Decimal("1000000")
    assert product.return_amount == Decimal("200000")
    assert product.return_rate_pct == Decimal("20")


def test_return_rate_is_none_without_principal(db_session):
    product = savings_product_service.create_product(
        db_session, "펀드", Decimal("1200000"), Decimal("0"), product_type="investment"
    )

    assert product.return_amount is None
    assert product.return_rate_pct is None


def test_return_rate_is_none_for_savings_type_even_with_principal(db_session):
    product = savings_product_service.create_product(
        db_session, "적금", Decimal("1200000"), Decimal("0"), product_type="savings", principal_amount=Decimal("1000000")
    )

    assert product.return_rate_pct is None


def test_update_product_changes_type(db_session):
    product = savings_product_service.create_product(
        db_session, "적금", Decimal("0"), Decimal("0"), product_type="savings"
    )

    updated = savings_product_service.update_product(
        db_session, product.id, "주식", Decimal("0"), Decimal("0"), product_type="investment"
    )

    assert updated is not None
    assert updated.product_type == "investment"


def test_set_growlio_link_stores_account_id(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))

    linked = savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    assert linked is not None
    assert linked.growlio_account_id == "growlio-acc-1"
    assert linked.auto_sync_enabled is True


def test_set_growlio_link_clearing_id_resets_auto_sync_and_last_synced(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    cleared = savings_product_service.set_growlio_link(db_session, product.id, None, True)

    assert cleared is not None
    assert cleared.growlio_account_id is None
    assert cleared.auto_sync_enabled is False
    assert cleared.last_synced_at is None


def test_set_growlio_link_rejects_account_already_linked_to_another_product(db_session):
    """같은 growlio 계좌를 두 상품에 연결하면 순자산에 두 번 잡히고 입출금도 두 번 나간다."""
    first = savings_product_service.create_product(db_session, "ETF", Decimal("0"), Decimal("0"))
    second = savings_product_service.create_product(db_session, "ETF 2", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, first.id, "growlio-acc-1", True)

    with pytest.raises(savings_product_service.GrowlioAccountAlreadyLinkedError):
        savings_product_service.set_growlio_link(db_session, second.id, "growlio-acc-1", True)
    # 같은 상품에 다시 저장(자동 동기화 토글 등)은 허용
    assert savings_product_service.set_growlio_link(db_session, first.id, "growlio-acc-1", False) is not None


def test_set_growlio_link_allows_account_of_deactivated_product(db_session):
    old = savings_product_service.create_product(db_session, "옛 ETF", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, old.id, "growlio-acc-1", True)
    savings_product_service.deactivate_product(db_session, old.id)
    new = savings_product_service.create_product(db_session, "새 ETF", Decimal("0"), Decimal("0"))

    assert savings_product_service.set_growlio_link(db_session, new.id, "growlio-acc-1", True) is not None


def test_adjust_balance_adds_in_database_not_on_stale_copy(db_session):
    """읽고-더하고-쓰면 그 사이 다른 쓰기(배우자의 동시 저축, 백그라운드 동기화)가 사라졌다."""
    from sqlalchemy import update

    from app.models.savings_product import SavingsProduct

    product = savings_product_service.create_product(db_session, "적금", Decimal("100"), Decimal("0"))
    assert product.current_balance == Decimal("100")  # 세션에 100으로 올라와 있다
    db_session.execute(
        update(SavingsProduct)
        .where(SavingsProduct.id == product.id)
        .values(current_balance=Decimal("300"))
        .execution_options(synchronize_session=False)
    )  # 다른 쓰기가 300으로 바꿈 — 세션 사본은 여전히 100

    savings_product_service.adjust_balance(db_session, product.id, Decimal("50"))
    db_session.commit()
    db_session.refresh(product)

    assert product.current_balance == Decimal("350")


def test_deactivate_product_clears_growlio_link(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    savings_product_service.deactivate_product(db_session, product.id)
    db_session.refresh(product)

    assert product.is_active is False
    assert product.growlio_account_id is None
    assert product.auto_sync_enabled is False
    assert product.last_synced_at is None


def test_sync_from_growlio_without_link_raises(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))

    with pytest.raises(GrowlioSyncError):
        savings_product_growlio_service.sync_from_growlio(db_session, product.id, "token", now=datetime(2026, 8, 3))


def test_sync_from_growlio_updates_balance_from_matching_account(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("100"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
            {"id": "growlio-acc-2", "name": "다른 계좌", "asset_type": "STOCK_KIS", "current_value_krw": 999.0},
        ],
    ):
        synced = savings_product_growlio_service.sync_from_growlio(
            db_session, product.id, "token", now=datetime(2026, 8, 3, 9, 0)
        )

    assert synced is not None
    assert synced.current_balance == Decimal("1234500.0")
    assert synced.last_synced_at == datetime(2026, 8, 3, 9, 0)


def test_sync_from_growlio_no_matching_account_raises(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("100"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-missing", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "growlio-acc-1", "name": "다른 계좌", "asset_type": "DEPOSIT", "current_value_krw": 1.0}],
    ):
        with pytest.raises(GrowlioSyncError):
            savings_product_growlio_service.sync_from_growlio(db_session, product.id, "token", now=datetime(2026, 8, 3))


def test_sync_from_growlio_propagates_not_configured_error(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("100"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        side_effect=GrowlioNotConfiguredError("not configured"),
    ):
        with pytest.raises(GrowlioNotConfiguredError):
            savings_product_growlio_service.sync_from_growlio(db_session, product.id, "token", now=datetime(2026, 8, 3))


def test_sync_all_from_growlio_syncs_every_linked_product_in_one_growlio_call(db_session):
    p1 = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, p1.id, "growlio-acc-1", True)
    p2 = savings_product_service.create_product(db_session, "펀드", Decimal("0"), Decimal("0"), product_type="investment")
    savings_product_service.set_growlio_link(db_session, p2.id, "growlio-acc-2", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "적금", "asset_type": "DEPOSIT", "current_value_krw": 1000000.0},
            {"id": "growlio-acc-2", "name": "펀드", "asset_type": "STOCK_KIS", "current_value_krw": 2000000.0},
        ],
    ) as mock_fetch:
        synced_count, failed = savings_product_growlio_service.sync_all_from_growlio(
            db_session, "token", now=datetime(2026, 8, 6, 9, 0)
        )

    mock_fetch.assert_called_once()
    assert synced_count == 2
    assert failed == []
    assert p1.current_balance == Decimal("1000000.0")
    assert p2.current_balance == Decimal("2000000.0")


def test_auto_sync_skips_products_with_unsent_growlio_pushes(db_session):
    """growlio에 아직 못 보낸 입금이 있는 계좌의 growlio 잔액엔 그 입금이 없다 — 자동 갱신이 덮으면 nestlio에서 사라진다.
    사용자가 누른 전체 동기화는 그대로 덮는다."""
    pending = savings_product_service.create_product(db_session, "적금", Decimal("300000"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, pending.id, "growlio-acc-1", True)
    clean = savings_product_service.create_product(db_session, "펀드", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, clean.id, "growlio-acc-2", True)
    growlio_push_service.stage(db_session, pending.id, "DEPOSIT", Decimal("300000"), date(2026, 8, 5))
    db_session.commit()
    accounts = [
        {"id": "growlio-acc-1", "name": "적금", "asset_type": "DEPOSIT", "current_value_krw": 0.0},
        {"id": "growlio-acc-2", "name": "펀드", "asset_type": "DEPOSIT", "current_value_krw": 5000.0},
    ]

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances", return_value=accounts
    ):
        synced_count, _ = savings_product_growlio_service.sync_all_from_growlio(
            db_session, "token", now=datetime(2026, 8, 6), auto_sync_only=True
        )
        assert synced_count == 1
        assert pending.current_balance == Decimal("300000")
        assert clean.current_balance == Decimal("5000.0")

        savings_product_growlio_service.sync_all_from_growlio(db_session, "token", now=datetime(2026, 8, 6))
    assert pending.current_balance == Decimal("0.0")


def test_sync_all_from_growlio_excludes_real_estate_products(db_session):
    product = savings_product_service.create_product(
        db_session, "아파트", Decimal("500000000"), Decimal("0"), product_type="real_estate"
    )
    product.growlio_account_id = "growlio-re-1"
    db_session.commit()

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances", return_value=[]
    ) as mock_fetch:
        synced_count, failed = savings_product_growlio_service.sync_all_from_growlio(db_session, "token", now=datetime(2026, 8, 6))

    mock_fetch.assert_not_called()
    assert synced_count == 0
    assert failed == []


def test_sync_all_from_growlio_reports_unmatched_products_without_raising(db_session):
    product = savings_product_service.create_product(db_session, "배우자적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-spouse", True)

    with patch("app.services.savings_product_growlio_service.growlio_client.fetch_account_balances", return_value=[]):
        synced_count, failed = savings_product_growlio_service.sync_all_from_growlio(db_session, "token", now=datetime(2026, 8, 6))

    assert synced_count == 0
    assert len(failed) == 1
    assert failed[0]["id"] == product.id


def test_sync_all_from_growlio_propagates_not_configured_error(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        side_effect=GrowlioNotConfiguredError("not configured"),
    ):
        with pytest.raises(GrowlioNotConfiguredError):
            savings_product_growlio_service.sync_all_from_growlio(db_session, "token", now=datetime(2026, 8, 6))


def test_list_growlio_accounts_excludes_bank_accounts(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1500000.0},
            {"id": "growlio-acc-2", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
        ],
    ):
        accounts = savings_product_growlio_service.list_growlio_accounts("token")

    assert [a["id"] for a in accounts] == ["growlio-acc-2"]


def test_list_growlio_accounts_excludes_real_estate(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "강남 아파트", "asset_type": "REAL_ESTATE", "current_value_krw": 600000000.0},
            {"id": "growlio-acc-2", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
        ],
    ):
        accounts = savings_product_growlio_service.list_growlio_accounts("token")

    assert [a["id"] for a in accounts] == ["growlio-acc-2"]


def test_import_from_growlio_skips_real_estate(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "강남 아파트", "asset_type": "REAL_ESTATE", "current_value_krw": 600000000.0},
            {"id": "growlio-acc-2", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
        ],
    ):
        created = savings_product_growlio_service.import_from_growlio(
            db_session, ["growlio-acc-1", "growlio-acc-2"], "token", _OWNER_ID, now=datetime(2026, 8, 6)
        )

    assert len(created) == 1
    assert created[0].growlio_account_id == "growlio-acc-2"


def test_import_from_growlio_skips_bank_accounts(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1500000.0},
            {"id": "growlio-acc-2", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
        ],
    ):
        created = savings_product_growlio_service.import_from_growlio(
            db_session, ["growlio-acc-1", "growlio-acc-2"], "token", _OWNER_ID, now=datetime(2026, 8, 6)
        )

    assert len(created) == 1
    assert created[0].growlio_account_id == "growlio-acc-2"


def test_import_from_growlio_creates_one_product_per_account_with_type_mapping(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1234500.0},
            {"id": "growlio-acc-2", "name": "키움 증권", "asset_type": "STOCK_KIWOOM", "current_value_krw": 5000000.0},
        ],
    ):
        created = savings_product_growlio_service.import_from_growlio(
            db_session, ["growlio-acc-1", "growlio-acc-2"], "token", _OWNER_ID, now=datetime(2026, 8, 6, 9, 0)
        )

    assert len(created) == 2
    by_account = {p.growlio_account_id: p for p in created}
    assert by_account["growlio-acc-1"].product_type == "savings"
    assert by_account["growlio-acc-1"].current_balance == Decimal("1234500.0")
    assert by_account["growlio-acc-2"].product_type == "investment"
    assert by_account["growlio-acc-2"].current_balance == Decimal("5000000.0")
    for product in created:
        assert product.auto_sync_enabled is True
        assert product.last_synced_at == datetime(2026, 8, 6, 9, 0)
        # 가져오기를 실행한 사람 = 그 growlio 계정의 실제 소유자
        assert product.owner_user_id == _OWNER_ID


def test_import_from_growlio_skips_already_linked_accounts(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민 자유적금", "asset_type": "DEPOSIT", "current_value_krw": 1.0},
            {"id": "growlio-acc-2", "name": "키움 증권", "asset_type": "STOCK_KIWOOM", "current_value_krw": 2.0},
        ],
    ):
        created = savings_product_growlio_service.import_from_growlio(
            db_session, ["growlio-acc-1", "growlio-acc-2"], "token", _OWNER_ID, now=datetime(2026, 8, 6)
        )

    assert len(created) == 1
    assert created[0].growlio_account_id == "growlio-acc-2"


def test_import_from_growlio_reimports_account_after_link_deactivated(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)
    savings_product_service.deactivate_product(db_session, product.id)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "일반계좌", "asset_type": "DEPOSIT", "current_value_krw": 3.0},
        ],
    ):
        created = savings_product_growlio_service.import_from_growlio(
            db_session, ["growlio-acc-1"], "token", _OWNER_ID, now=datetime(2026, 8, 6)
        )

    assert len(created) == 1
    assert created[0].growlio_account_id == "growlio-acc-1"


def test_actuals_for_month_sums_transactions_linked_to_product(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 7, 5), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("20000"), transaction_date=date(2026, 7, 20), savings_product_id=product.id
    )

    actuals = savings_product_plan_service.actuals_for_month(db, "2026-07")

    assert actuals[product.id] == Decimal("50000")


def test_actuals_for_month_excludes_other_months(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 7, 31), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("40000"), transaction_date=date(2026, 8, 1), savings_product_id=product.id
    )

    actuals = savings_product_plan_service.actuals_for_month(db, "2026-07")

    assert actuals[product.id] == Decimal("30000")


def test_actuals_for_month_excludes_unlinked_transactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1))

    actuals = savings_product_plan_service.actuals_for_month(db, "2026-07")

    assert actuals == {}


def test_actuals_for_month_separates_multiple_products(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    savings_product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("0"))
    investment_product = savings_product_service.create_product(
        db, "펀드", Decimal("0"), Decimal("0"), product_type="investment"
    )

    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("30000"),
        transaction_date=date(2026, 7, 1),
        savings_product_id=savings_product.id,
    )
    transaction_service.create_transaction(
        db,
        user_id=user.id,
        category_id=savings_category.id,
        type_="expense",
        amount=Decimal("70000"),
        transaction_date=date(2026, 7, 2),
        savings_product_id=investment_product.id,
    )

    actuals = savings_product_plan_service.actuals_for_month(db, "2026-07")

    assert actuals[savings_product.id] == Decimal("30000")
    assert actuals[investment_product.id] == Decimal("70000")


def test_compute_plan_summary_matches_planned_and_actual_per_product(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1), savings_product_id=product.id
    )

    summary = savings_product_plan_service.compute_plan_summary(db, "2026-07")

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert item["planned"] == Decimal("100000")
    assert item["actual"] == Decimal("50000")
    assert item["pct"] == 50.0
    assert summary["savings"]["planned"] == Decimal("100000")
    assert summary["savings"]["actual"] == Decimal("50000")


def test_trailing_average_actuals_averages_months_before_anchor(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("40000"), transaction_date=date(2026, 5, 10), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("60000"), transaction_date=date(2026, 6, 10), savings_product_id=product.id
    )
    # anchor 월(7월) 거래는 평균 계산에서 제외돼야 한다
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("999999"), transaction_date=date(2026, 7, 1), savings_product_id=product.id
    )

    avg = savings_product_plan_service.trailing_average_actuals(db, "2026-07", months=2)

    assert avg[product.id] == Decimal("50000")  # (40000+60000)/2


def test_compute_plan_summary_includes_suggested_monthly_saving_amount(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("80000"), transaction_date=date(2026, 6, 10), savings_product_id=product.id
    )

    summary = savings_product_plan_service.compute_plan_summary(db, "2026-07")

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert item["suggested_monthly_saving_amount"] == Decimal("26667")  # 80000/3, 원 단위 반올림


def test_compute_plan_summary_excludes_real_estate_products(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(
        db, "아파트", Decimal("500000000"), Decimal("0"), product_type="real_estate"
    )

    summary = savings_product_plan_service.compute_plan_summary(db, "2026-07")

    assert summary["items"] == []
    assert summary["savings"]["pct"] is None
    assert summary["investment"]["pct"] is None


def test_actuals_for_year_sums_transactions_within_year(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 1, 5), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("20000"), transaction_date=date(2026, 8, 20), savings_product_id=product.id
    )

    actuals = savings_product_plan_service.actuals_for_year(db, 2026)

    assert actuals[product.id] == Decimal("50000")


def test_actuals_for_year_excludes_other_years(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 12, 31), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("40000"), transaction_date=date(2027, 1, 1), savings_product_id=product.id
    )

    actuals = savings_product_plan_service.actuals_for_year(db, 2026)

    assert actuals[product.id] == Decimal("30000")


def test_compute_annual_plan_summary_uses_elapsed_months_for_target_to_date(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 8, 15))

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert summary["elapsed_months"] == 8
    assert item["target_to_date"] == Decimal("800000")
    assert item["annual_target"] == Decimal("1200000")


def test_compute_annual_plan_summary_past_year_uses_full_12_months(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2025, as_of=date(2026, 8, 15))

    assert summary["elapsed_months"] == 12


def test_compute_annual_plan_summary_future_year_has_zero_elapsed_months(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2027, as_of=date(2026, 8, 15))

    assert summary["elapsed_months"] == 0
    assert summary["savings"]["target_to_date"] == Decimal("0")


def test_compute_annual_plan_summary_catches_up_after_a_skipped_month(seeded_db):
    """1월에 계획을 걸렀다가 2월에 2달치를 몰아 넣으면, 월별 뷰는 1월을 여전히 critical로 보지만
    연간 누적 뷰는 2월 시점에 계획대로 납입한 것으로(ok) 인정해야 한다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("200000"), transaction_date=date(2026, 2, 10), savings_product_id=product.id
    )

    monthly_summary = savings_product_plan_service.compute_plan_summary(db, "2026-01")
    monthly_item = next(i for i in monthly_summary["items"] if i["id"] == product.id)
    assert monthly_item["status"] == "critical"

    annual_summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 2, 20))
    annual_item = next(i for i in annual_summary["items"] if i["id"] == product.id)
    assert annual_item["target_to_date"] == Decimal("200000")
    assert annual_item["actual"] == Decimal("200000")
    assert annual_item["pct"] == 100.0
    assert annual_item["status"] == "ok"


def test_compute_annual_plan_summary_group_annual_pct_uses_full_year_target(seeded_db):
    """그룹 pct는 target_to_date(지금까지 목표) 대비라 연말에 몰린 계획 때문에 100%를 넘어도,
    annual_pct는 annual_target(연간 전체) 대비라 같은 상황에서 낮게 나온다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("0"))
    savings_product_plan_service.upsert_annual_plan(
        db,
        product.id,
        2026,
        "2026-01",
        "2026-12",
        [
            {"year_month": "2026-01", "target_amount": Decimal("100000")},
            {"year_month": "2026-12", "target_amount": Decimal("1100000")},
        ],
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("400000"), transaction_date=date(2026, 1, 10), savings_product_id=product.id
    )

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 1, 31))

    assert summary["savings"]["target_to_date"] == Decimal("100000")
    assert summary["savings"]["annual_target"] == Decimal("1200000")
    assert summary["savings"]["pct"] == 400.0
    assert summary["savings"]["annual_pct"] == pytest.approx(33.333, rel=1e-3)


def test_compute_annual_plan_summary_excludes_real_estate_products(seeded_db):
    db = seeded_db["db"]
    savings_product_service.create_product(
        db, "아파트", Decimal("500000000"), Decimal("0"), product_type="real_estate"
    )

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 8, 15))

    assert summary["items"] == []
    assert summary["savings"]["pct"] is None
    assert summary["investment"]["pct"] is None


def test_get_annual_plan_defaults_to_monthly_saving_amount_when_unset(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("100000"))

    plan = savings_product_plan_service.get_annual_plan(db_session, product.id, 2026)

    assert plan["start_month"] == "2026-01"
    assert plan["end_month"] == "2026-12"
    assert [t["target_amount"] for t in plan["monthly_targets"]] == [Decimal("100000")] * 12


def test_get_annual_plan_returns_none_for_missing_product(db_session):
    assert savings_product_plan_service.get_annual_plan(db_session, 999, 2026) is None


def test_upsert_annual_plan_creates_and_reflects_in_get(db_session):
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("100000"))

    savings_product_plan_service.upsert_annual_plan(
        db_session,
        product.id,
        2026,
        "2026-06",
        "2026-12",
        [{"year_month": f"2026-{m:02d}", "target_amount": Decimal("200000")} for m in range(6, 13)],
    )

    plan = savings_product_plan_service.get_annual_plan(db_session, product.id, 2026)
    assert plan["start_month"] == "2026-06"
    assert plan["end_month"] == "2026-12"
    assert len(plan["monthly_targets"]) == 7
    assert all(t["target_amount"] == Decimal("200000") for t in plan["monthly_targets"])


def test_upsert_annual_plan_replaces_months_dropped_from_period(db_session):
    """적용 기간을 좁혀 다시 저장하면 빠진 달의 행은 delete-orphan으로 삭제된다."""
    product = savings_product_service.create_product(db_session, "적금", Decimal("0"), Decimal("0"))
    savings_product_plan_service.upsert_annual_plan(
        db_session,
        product.id,
        2026,
        "2026-01",
        "2026-12",
        [{"year_month": f"2026-{m:02d}", "target_amount": Decimal("50000")} for m in range(1, 13)],
    )

    savings_product_plan_service.upsert_annual_plan(
        db_session,
        product.id,
        2026,
        "2026-01",
        "2026-03",
        [{"year_month": f"2026-{m:02d}", "target_amount": Decimal("50000")} for m in range(1, 4)],
    )

    plan = savings_product_plan_service.get_annual_plan(db_session, product.id, 2026)
    assert [t["year_month"] for t in plan["monthly_targets"]] == ["2026-01", "2026-02", "2026-03"]


def test_upsert_annual_plan_returns_none_for_missing_product(db_session):
    assert savings_product_plan_service.upsert_annual_plan(db_session, 999, 2026, "2026-01", "2026-12", []) is None


def test_compute_plan_summary_uses_grid_target_when_configured(seeded_db):
    """그리드에 그 달 목표가 설정된 상품은 monthly_saving_amount가 아니라 그리드 값을 계획액으로
    쓴다 — 폴백은 그리드가 없을 때만 적용된다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2026, "2026-01", "2026-12", [{"year_month": "2026-07", "target_amount": Decimal("300000")}]
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("50000"), transaction_date=date(2026, 7, 1), savings_product_id=product.id
    )

    summary = savings_product_plan_service.compute_plan_summary(db, "2026-07")

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert item["planned"] == Decimal("300000")


def test_compute_plan_summary_falls_back_to_monthly_saving_amount_for_unconfigured_month(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2026, "2026-01", "2026-12", [{"year_month": "2026-07", "target_amount": Decimal("300000")}]
    )

    summary = savings_product_plan_service.compute_plan_summary(db, "2026-08")

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert item["planned"] == Decimal("100000")


def test_compute_annual_plan_summary_uses_grid_targets_and_falls_back_per_month(seeded_db):
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    # 1~3월 기간, 1월만 그리드로 다르게 지정 — 기간 안 빈 달은 monthly_saving_amount, 기간 밖(4월~)은 0
    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2026, "2026-01", "2026-03", [{"year_month": "2026-01", "target_amount": Decimal("500000")}]
    )

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 5, 15))

    item = next(i for i in summary["items"] if i["id"] == product.id)
    # target_to_date(경과 5개월) = 1월 500000(그리드) + 2·3월 100000(폴백) + 4·5월 0(기간 밖)
    assert item["target_to_date"] == Decimal("700000")
    assert item["annual_target"] == Decimal("700000")


def test_months_outside_saved_plan_period_plan_zero_not_monthly_amount(seeded_db):
    """3~12월로 저장한 계획의 1~2월이 monthly_saving_amount로 채워져 페이스 경고·연속 달성·월말 리마인더가 부풀었다."""
    db = seeded_db["db"]
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    savings_product_plan_service.upsert_annual_plan(
        db,
        product.id,
        2026,
        "2026-03",
        "2026-12",
        [{"year_month": f"2026-{m:02d}", "target_amount": Decimal("200000")} for m in range(3, 13)],
    )

    assert savings_product_plan_service.plan_totals_for_month(db, "2026-02")[0] == Decimal("0")
    assert savings_product_plan_service.plan_totals_for_month(db, "2026-03")[0] == Decimal("200000")
    # 계획이 없는 해는 그대로 monthly_saving_amount
    assert savings_product_plan_service.plan_totals_for_month(db, "2027-01")[0] == Decimal("100000")


def test_import_from_growlio_propagates_not_configured_error(db_session):
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        side_effect=GrowlioNotConfiguredError("not configured"),
    ):
        with pytest.raises(GrowlioNotConfiguredError):
            savings_product_growlio_service.import_from_growlio(db_session, ["growlio-acc-1"], "token", _OWNER_ID, now=datetime(2026, 8, 6))


def test_sync_from_growlio_fills_principal_for_investment_product(db_session):
    """growlio가 원금(invested_amount_krw)을 주면 투자 상품의 principal_amount를 채워 수익·수익률이 계산된다."""
    product = savings_product_service.create_product(
        db_session, "ETF", Decimal("0"), Decimal("0"), product_type="investment"
    )
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[
            {
                "id": "growlio-acc-1",
                "name": "ETF",
                "asset_type": "STOCK_KIS",
                "current_value_krw": 1_200_000.0,
                "invested_amount_krw": 1_000_000.0,
            }
        ],
    ):
        synced = savings_product_growlio_service.sync_from_growlio(db_session, product.id, "token", now=datetime(2026, 9, 1))

    assert synced.principal_amount == Decimal("1000000.0")
    assert synced.return_amount == Decimal("200000.0")
    assert synced.return_rate_pct == Decimal("20")


def test_sync_from_growlio_keeps_principal_when_growlio_omits_it(db_session):
    product = savings_product_service.create_product(
        db_session, "ETF", Decimal("0"), Decimal("0"), product_type="investment", principal_amount=Decimal("500")
    )
    savings_product_service.set_growlio_link(db_session, product.id, "growlio-acc-1", True)

    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "growlio-acc-1", "name": "ETF", "asset_type": "STOCK_KIS", "current_value_krw": 800.0}],
    ):
        synced = savings_product_growlio_service.sync_from_growlio(db_session, product.id, "token", now=datetime(2026, 9, 1))

    assert synced.principal_amount == Decimal("500")


def test_plan_totals_for_months_matches_per_month_and_spans_years(seeded_db, count_selects):
    """연속 달성(6개월) 계산용 일괄 버전 — 달마다 부르던 결과와 같고, 연도 경계를 넘어도 맞으며,
    조회 수가 달 수에 비례하지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("50000"))
    savings_product_plan_service.upsert_annual_plan(
        db, product.id, 2026, "2026-01", "2026-12", [{"year_month": "2026-01", "target_amount": Decimal("70000")}]
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("60000"), transaction_date=date(2025, 12, 5), savings_product_id=product.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("80000"), transaction_date=date(2026, 1, 20), savings_product_id=product.id
    )
    months = ["2025-11", "2025-12", "2026-01", "2026-02"]

    with count_selects() as n:
        batch = savings_product_plan_service.plan_totals_for_months(db, months)

    assert batch == {ym: savings_product_plan_service.plan_totals_for_month(db, ym) for ym in months}
    assert batch["2025-12"] == (Decimal("50000"), Decimal("60000"))
    assert batch["2026-01"] == (Decimal("70000"), Decimal("80000"))
    assert n[0] <= 4  # 상품 1 + 연도별 목표 2 + 실적 1


def test_plan_view_defaults_to_this_month_and_uses_household_budget_thresholds(seeded_db):
    """라우터가 하던 조합(달 기본값·가구 임계값)을 서비스가 한다 — 가구가 바꾼 예산 %로 상태가 나와야 한다."""
    from app.services import coaching_settings_service

    db = seeded_db["db"]
    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"), "savings")
    view = savings_product_plan_service.plan_view(db, None, date(2026, 7, 15))
    assert view["year_month"] == "2026-07"

    with patch.object(coaching_settings_service, "budget_thresholds", return_value=(10.0, 20.0)) as thresholds:
        savings_product_plan_service.plan_view(db, "2026-06", date(2026, 7, 15))
        annual = savings_product_plan_service.annual_plan_view(db, None, date(2026, 7, 15))
    assert thresholds.call_count == 2
    assert annual["year"] == 2026


def test_compute_annual_plan_summary_ignores_payments_dated_after_this_month(seeded_db):
    """미리 넣은 다음 달 납입은 아직 "지금까지 실적"이 아니다 — 누적 목표가 이번 달까지라 실적도 이번 달까지."""
    db, user = seeded_db["db"], seeded_db["user"]
    savings_category = _add_savings_category(db)
    product = savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))
    for tx_date in (date(2026, 8, 31), date(2026, 9, 1)):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=savings_category.id, type_="expense", amount=Decimal("100000"),
            transaction_date=tx_date, savings_product_id=product.id,
        )

    summary = savings_product_plan_service.compute_annual_plan_summary(db, 2026, as_of=date(2026, 8, 15))

    item = next(i for i in summary["items"] if i["id"] == product.id)
    assert item["actual"] == Decimal("100000")
