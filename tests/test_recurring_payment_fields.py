"""반복거래의 결제 칸(계좌·카드·쓴 사람·결제수단) — 저장 규칙과 자동 생성 거래로 넘기기."""

from datetime import date, datetime
from decimal import Decimal
from functools import partial

import pytest

from app.services import account_service, card_service, recurring_service, transaction_report_service
from app.services.card_service import CardNotFoundError
from app.services.transaction_service import InvalidTransactionReferenceError
from tests.factories import make_user

make_spouse = partial(make_user, email="spouse2@example.com", display_name="배우자")
START = date(2026, 8, 1)


def _recurring(seeded_db, **kw):
    return recurring_service.create_recurring(
        seeded_db["db"],
        name="통신비",
        category_id=seeded_db["rent"].id,
        amount=Decimal("55000"),
        frequency="monthly",
        start_date=START,
        created_by=seeded_db["user"].id,
        **kw,
    )


def _account(db, name="생활비 통장"):
    return account_service.create_account(db, name=name, account_type="checking", initial_balance=Decimal("1000000"))


def test_card_copies_payment_account_and_kind(seeded_db):
    db = seeded_db["db"]
    account = _account(db)
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)

    recurring = _recurring(seeded_db, card_id=card.id, account_id=None, payment_method="cash")

    assert (recurring.card_id, recurring.account_id, recurring.payment_method) == (card.id, account.id, "debit_card")


def test_generated_transaction_carries_payment_fields_and_reduces_balance(seeded_db):
    db = seeded_db["db"]
    spouse = make_spouse(db)
    account = _account(db)
    card = card_service.create_card(db, name="신용카드", card_type="credit", payment_account_id=account.id)
    recurring = _recurring(seeded_db, card_id=card.id, owner_user_id=spouse.id)

    [tx] = recurring_service.generate_due_transactions(db, today=START)

    assert (tx.card_id, tx.account_id, tx.payment_method, tx.owner_user_id) == (
        card.id,
        account.id,
        "credit_card",
        spouse.id,
    )
    assert tx.user_id == seeded_db["user"].id  # 기록자는 그대로 만든 사람
    assert tx.recurring_expense_id == recurring.id
    assert account_service.balances_for(db, [account.id])[account.id] == Decimal("945000")
    by_owner = transaction_report_service.expense_by_owner(db, START, START, category_types=("fixed",))
    assert by_owner == {spouse.id: Decimal("55000")}


def test_generation_uses_cards_current_payment_account(seeded_db):
    db = seeded_db["db"]
    old, new = _account(db, "옛 통장"), _account(db, "새 통장")
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=old.id)
    _recurring(seeded_db, card_id=card.id)
    card_service.update_card(db, card.id, name="체크카드", card_type="debit", payment_account_id=new.id)

    [tx] = recurring_service.generate_due_transactions(db, today=START)

    assert tx.account_id == new.id


def test_inactive_card_account_and_removed_owner_are_dropped_not_failed(seeded_db):
    db = seeded_db["db"]
    spouse = make_spouse(db)
    account = _account(db)
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)
    _recurring(seeded_db, card_id=card.id, owner_user_id=spouse.id)
    card.is_active = False
    account.is_active = False
    spouse.removed_at = datetime(2026, 7, 20)
    db.commit()

    [tx] = recurring_service.generate_due_transactions(db, today=START)

    assert (tx.card_id, tx.account_id, tx.owner_user_id) == (None, None, None)
    assert tx.payment_method == "debit_card"  # 저장된 결제수단은 그대로


def test_inactive_card_falls_back_to_stored_account_if_active(seeded_db):
    db = seeded_db["db"]
    account = _account(db)
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)
    _recurring(seeded_db, card_id=card.id)
    card.is_active = False
    db.commit()

    [tx] = recurring_service.generate_due_transactions(db, today=START)

    assert (tx.card_id, tx.account_id) == (None, account.id)


def test_new_references_must_be_active(seeded_db):
    db = seeded_db["db"]
    account = _account(db)
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)
    spouse = make_spouse(db, removed_at=datetime(2026, 7, 20))
    card.is_active = False
    account.is_active = False
    db.commit()

    with pytest.raises(CardNotFoundError):
        _recurring(seeded_db, card_id=card.id)
    with pytest.raises(InvalidTransactionReferenceError, match="계좌"):
        _recurring(seeded_db, account_id=account.id)
    with pytest.raises(InvalidTransactionReferenceError, match="소유자"):
        _recurring(seeded_db, owner_user_id=spouse.id)


def test_update_keeps_inactive_card_but_rejects_switching_to_one(seeded_db):
    db = seeded_db["db"]
    account = _account(db)
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)
    other = card_service.create_card(db, name="다른 카드", card_type="credit", payment_account_id=account.id)
    recurring = _recurring(seeded_db, card_id=card.id)
    card.is_active = False
    other.is_active = False
    db.commit()

    # 카드가 그대로면 이름 등은 고칠 수 있고 저장된 계좌·결제수단도 유지된다
    updated = recurring_service.update_recurring(db, recurring.id, today=START, name="휴대폰", card_id=card.id)
    assert (updated.name, updated.account_id, updated.payment_method) == ("휴대폰", account.id, "debit_card")
    with pytest.raises(CardNotFoundError):
        recurring_service.update_recurring(db, recurring.id, today=START, card_id=other.id)


def test_update_switching_card_recopies_and_clearing_card_keeps_given_account(seeded_db):
    db = seeded_db["db"]
    first, second = _account(db, "첫 통장"), _account(db, "둘째 통장")
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=first.id)
    credit = card_service.create_card(db, name="신용카드", card_type="credit", payment_account_id=second.id)
    recurring = _recurring(seeded_db, card_id=card.id)

    updated = recurring_service.update_recurring(db, recurring.id, today=START, card_id=credit.id)
    assert (updated.account_id, updated.payment_method) == (second.id, "credit_card")

    updated = recurring_service.update_recurring(
        db, recurring.id, today=START, card_id=None, account_id=first.id, payment_method="transfer"
    )
    assert (updated.card_id, updated.account_id, updated.payment_method) == (None, first.id, "transfer")
