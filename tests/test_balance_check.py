"""통장 잔액 맞추기 — 오늘 실제 잔액에 여러 계좌를 한꺼번에."""

from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.services import account_service
from tests.factories import make_transaction

D = Decimal
NOW = datetime(2026, 7, 15, 9, 0)
CREATED = datetime(2026, 5, 1, 9, 0)


@pytest.fixture
def living(seeded_db):
    """오늘까지 30만(50만 - 20만), 다음 주 월세 10만을 미리 적어 화면 잔액은 20만."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    account = account_service.create_account(db, "생활비", "bank", D("500000"), now=CREATED)
    make_transaction(db, user, rent, "200000", date(2026, 7, 10), account_id=account.id)
    make_transaction(db, user, rent, "100000", date(2026, 7, 20), account_id=account.id)
    return db, account


def test_list_shows_today_balance_without_future_transactions(living):
    db, account = living
    [row] = account_service.list_balance_checks(db, NOW.date())
    assert (row["account_id"], row["balance"], row["checked_at"]) == (account.id, D("300000"), CREATED)

    account.last_synced_at = NOW
    db.commit()
    assert account_service.list_balance_checks(db, NOW.date())[0]["checked_at"] == NOW


def test_reconcile_matches_today_and_keeps_future_transactions(living):
    db, account = living
    other = account_service.create_account(db, "비상금", "bank", D("1000"), now=CREATED)
    account_service.reconcile_balances(db, {account.id: D("280000")}, now=NOW)

    rows = {r["account_id"]: r for r in account_service.list_balance_checks(db, NOW.date())}
    assert (rows[account.id]["balance"], rows[account.id]["checked_at"]) == (D("280000"), NOW)
    assert (rows[other.id]["balance"], rows[other.id]["checked_at"]) == (D("1000"), CREATED)
    assert account_service.balances_for(db, [account.id])[account.id] == D("180000")  # 미리 적은 10만은 그 위에 그대로


def _growlio(value: float):
    return patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "g-1", "name": "생활비", "asset_type": "BANK_ACCOUNT", "current_value_krw": value}],
    )


def _sync(db, account, value):
    account.growlio_account_id = "g-1"
    db.commit()
    with _growlio(float(value)):
        account_service.sync_account(db, account.id, "token", now=NOW)


def _sync_all(db, account, value):
    account.growlio_account_id = "g-1"
    db.commit()
    with _growlio(float(value)):
        account_service.sync_all_accounts(db, "token", now=NOW)


def _edit(db, account, value):
    account_service.update_account(db, account.id, account.name, "bank", value, now=NOW)


@pytest.mark.parametrize("apply", [_sync, _sync_all, _edit])
def test_bank_balance_is_taken_as_today_even_with_future_transactions(living, apply):
    db, account = living
    apply(db, account, D("280000"))
    [row] = account_service.list_with_balances(db, NOW.date())
    assert (row["today_balance"], row["balance"]) == (D("280000"), D("180000"))
    # 미리 적은 날이 지나면 그만큼 줄어든다
    assert account_service.balances_on(db, [account], date(2026, 7, 20))[account.id] == D("180000")


def test_reconcile_changes_nothing_when_any_account_is_missing(living):
    db, account = living
    closed = account_service.create_account(db, "옛 통장", "bank", D("0"))
    account_service.deactivate_account(db, closed.id)
    with pytest.raises(account_service.AccountNotFoundError):
        account_service.reconcile_balances(db, {account.id: D("1"), closed.id: D("1")}, now=NOW)
    db.refresh(account)
    assert (account.initial_balance, account.balance_checked_at) == (D("500000"), CREATED)


def test_update_account_marks_check_only_when_balance_changes(living):
    db, account = living
    account_service.update_account(db, account.id, "새 이름", "bank", D("300000"), now=NOW)
    assert account.balance_checked_at == CREATED
    account_service.update_account(db, account.id, "새 이름", "bank", D("310000"), now=NOW)
    assert account.balance_checked_at == NOW
