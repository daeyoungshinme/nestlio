"""거래 한꺼번에 고치기 — 카테고리·쓴 사람·결제, 원자성, 환불 따라가기, 저축·대출 잔액 불변."""

from datetime import date
from decimal import Decimal

import pytest

from app.errors import DomainError
from app.models.category import Category
from app.models.loan import Loan
from app.models.transaction import Transaction
from app.services import (
    account_service,
    card_service,
    transaction_bulk_edit_service,
    transaction_refund_service,
)
from app.services.card_service import CardNotFoundError
from app.services.transaction_refund_service import RefundNotAllowedError
from app.services.transaction_service import InvalidTransactionReferenceError
from app.services.transaction_validation import InvalidCategoryKindError, InvalidSavingsLinkError
from tests.factories import make_transaction, make_user


def _edit(db, txs, **changes):
    return transaction_bulk_edit_service.bulk_edit(db, [tx.id for tx in txs], changes)


def _get(db, tx):
    db.expire_all()
    return db.get(Transaction, tx.id)


def _refund(db, tx, user, amount="3000"):
    return transaction_refund_service.create_refund(
        db, tx.id, user_id=user.id, amount=Decimal(amount), transaction_date=date(2026, 8, 10)
    )


@pytest.fixture
def savings_category(seeded_db):
    category = Category(name="저축", type="fixed", is_savings=True)
    seeded_db["db"].add(category)
    seeded_db["db"].commit()
    return category


def test_changes_only_given_fields_and_counts_real_changes(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    a = make_transaction(db, user, food, description="마트", owner_user_id=user.id, payment_method="cash")
    already = make_transaction(db, user, rent)

    assert _edit(db, [a, already, a], category_id=rent.id) == 1

    a = _get(db, a)
    assert (a.category_id, a.owner_user_id, a.payment_method, a.description) == (rent.id, user.id, "cash", "마트")


def test_owner_can_be_spouse_or_shared(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    tx = make_transaction(db, user, food, owner_user_id=user.id)

    assert _edit(db, [tx], owner_user_id=spouse.id) == 1
    assert _get(db, tx).owner_user_id == spouse.id
    assert _edit(db, [tx], owner_user_id=None) == 1
    assert _get(db, tx).owner_user_id is None


def test_card_copies_payment_account_and_keeps_account_of_same_card(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old_account = account_service.create_account(db, "옛 통장", "bank", Decimal("0"))
    new_account = account_service.create_account(db, "새 통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "생활카드", "credit", old_account.id)
    paid = make_transaction(db, user, food, card_id=card.id)
    cash = make_transaction(db, user, food, payment_method="cash")
    card_service.get_active_card(db, card.id).payment_account_id = new_account.id
    db.commit()

    assert _edit(db, [paid, cash], card_id=card.id) == 1

    cash = _get(db, cash)
    assert (cash.card_id, cash.account_id, cash.payment_method) == (card.id, new_account.id, "credit_card")
    assert _get(db, paid).account_id == old_account.id  # 이미 그 카드로 낸 거래는 실제로 나간 계좌에 남는다


def test_account_detaches_card_but_keeps_other_payment_method(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("0"))
    card = card_service.create_card(db, "생활카드", "debit", None)
    by_card = make_transaction(db, user, food, card_id=card.id)
    other = make_transaction(db, user, food, payment_method="other")

    assert _edit(db, [by_card, other], account_id=account.id) == 2

    by_card, other = _get(db, by_card), _get(db, other)
    assert (by_card.card_id, by_card.account_id, by_card.payment_method) == (None, account.id, "transfer")
    assert (other.account_id, other.payment_method) == (account.id, "other")


def test_refund_follows_original_only_where_it_matched(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    spouse = make_user(db)
    tx = make_transaction(db, user, food, "10000", owner_user_id=user.id)
    refund = _refund(db, tx, user)
    refund.owner_user_id = None  # 규칙 전에 따로 바꿔 둔 환불
    db.commit()

    assert _edit(db, [tx], category_id=rent.id, owner_user_id=spouse.id) == 1

    refund = _get(db, refund)
    assert (refund.category_id, refund.owner_user_id) == (rent.id, None)


def test_linked_refund_alone_is_conflict_but_with_original_is_fine(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    tx = make_transaction(db, user, food, "10000")
    refund = _refund(db, tx, user)

    with pytest.raises(RefundNotAllowedError):
        _edit(db, [refund], category_id=rent.id)
    db.rollback()

    assert _edit(db, [tx, refund], category_id=rent.id) == 2
    assert _get(db, refund).category_id == rent.id


def test_one_bad_row_changes_nothing(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    ok = make_transaction(db, user, food)
    income = make_transaction(db, user, seeded_db["salary"], type_="income")

    with pytest.raises(InvalidCategoryKindError):
        _edit(db, [ok, income], category_id=rent.id)
    db.rollback()
    assert _get(db, ok).category_id == food.id

    with pytest.raises(transaction_bulk_edit_service.BulkEditTransactionNotFoundError):
        transaction_bulk_edit_service.bulk_edit(db, [ok.id, 99999], {"category_id": rent.id})
    db.rollback()
    assert _get(db, ok).category_id == food.id


def test_savings_links_loans_and_refunds_block_category_crossing(seeded_db, savings_category):
    from app.services import savings_product_service

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    product = savings_product_service.create_product(
        db, name="적금", product_type="savings", monthly_saving_amount=Decimal("0"), current_balance=Decimal("0")
    )
    saving = make_transaction(db, user, savings_category, "50000", savings_product_id=product.id)
    refunded = make_transaction(db, user, food, "10000")
    refund = _refund(db, refunded, user)
    loan = Loan(
        name="주택대출", balance=Decimal("1000000"), monthly_payment=Decimal("10000"), interest_rate=Decimal("3")
    )
    db.add(loan)
    db.commit()
    repaid = make_transaction(db, user, food, "10000", loan_id=loan.id)

    with pytest.raises(InvalidSavingsLinkError):
        _edit(db, [saving], category_id=food.id)
    for tx in (refunded, refund, repaid):
        with pytest.raises(DomainError):
            _edit(db, [tx], category_id=savings_category.id)
    db.rollback()

    # 쓴 사람만 바꾸면 저축상품·대출 잔액은 그대로다
    balances = (product.current_balance, loan.balance)
    assert _edit(db, [saving, repaid], owner_user_id=user.id) == 2
    db.refresh(product)
    db.refresh(loan)
    assert (product.current_balance, loan.balance) == balances
    assert _get(db, repaid).loan_id == loan.id


def test_rejects_inactive_targets_and_card_on_income(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "옛 통장", "bank", Decimal("0"))
    account.is_active = False
    card = card_service.create_card(db, "옛 카드", "credit", None)
    card_service.deactivate_card(db, card.id)
    live = card_service.create_card(db, "새 카드", "credit", None)
    gone = make_user(db)
    gone.removed_at = gone.created_at
    db.commit()
    tx = make_transaction(db, user, food)
    income = make_transaction(db, user, seeded_db["salary"], type_="income")

    with pytest.raises(InvalidTransactionReferenceError):
        _edit(db, [tx], account_id=account.id)
    with pytest.raises(InvalidTransactionReferenceError):
        _edit(db, [tx], owner_user_id=gone.id)
    with pytest.raises(CardNotFoundError):
        _edit(db, [tx], card_id=card.id)
    with pytest.raises(transaction_bulk_edit_service.InvalidBulkEditError):
        _edit(db, [income], card_id=live.id)


def test_query_count_does_not_grow_with_rows(seeded_db):
    from sqlalchemy import event

    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))

    def count(n: int) -> int:
        txs = [make_transaction(db, user, food) for _ in range(n)]
        ids = [tx.id for tx in txs]
        db.expire_all()
        seen = []
        listener = lambda *args: seen.append(args[2]) if args[2].lstrip().upper().startswith("SELECT") else None  # noqa: E731
        event.listen(db.get_bind(), "before_cursor_execute", listener)
        try:
            transaction_bulk_edit_service.bulk_edit(db, ids, {"category_id": rent.id})
        finally:
            event.remove(db.get_bind(), "before_cursor_execute", listener)
        return len(seen)

    assert count(12) == count(2)
