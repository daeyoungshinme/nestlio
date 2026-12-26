"""transaction_trash_service 전용 — 기본 삭제·되돌리기는 test_transaction_service.py, 환불 다시 잇기는
test_transaction_refund_service.py가 본다. 여기는 거기서 단언하지 않던 분기."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.deleted_transaction import DeletedTransaction
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction
from app.services import transaction_refund_service, transaction_service, transaction_trash_service
from tests.factories import make_transaction


def test_stage_snapshot_replaces_leftover_snapshot_of_same_id(seeded_db):
    """같은 id의 옛 스냅샷이 남아 있으면(되돌린 뒤 다시 지움) 지금 값으로 덮는다 — 옛 값으로 되살아나면 안 된다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "1000", description="옛 메모")
    db.add(DeletedTransaction(id=tx.id, snapshot={"description": "옛 메모"}, deleted_by_id=None))
    db.commit()
    tx.description = "새 메모"
    db.commit()

    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)

    snapshot = db.get(DeletedTransaction, tx.id)
    assert (snapshot.snapshot["description"], snapshot.deleted_by_id) == ("새 메모", user.id)
    restored, _ = transaction_trash_service.restore_deleted(db, tx.id)
    assert restored.description == "새 메모"


def test_restoring_refund_whose_category_became_savings_is_refused(seeded_db):
    """지운 환불의 카테고리가 그 사이 저축이 되면 잇지도 못하고, 되살리면 쓴 돈이 실제보다 줄어 409."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund = transaction_refund_service.create_refund(
        db, tx.id, user_id=user.id, amount=Decimal("10000"), transaction_date=date(2026, 8, 10)
    )
    transaction_service.delete_transaction(db, refund.id)
    food.is_savings = True
    db.commit()

    with pytest.raises(transaction_trash_service.TransactionNotRestorableError, match="저축"):
        transaction_trash_service.restore_deleted(db, refund.id)
    db.rollback()
    assert db.get(Transaction, refund.id) is None
    assert db.get(DeletedTransaction, refund.id) is not None


def test_restore_clears_link_to_deleted_recurring_expense(seeded_db):
    """그 사이 지운 반복거래는 연결만 비운다 — 남기면 FK 위반으로 되살리기 전체가 실패한다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    recurring = RecurringExpense(
        name="구독", category_id=food.id, amount=Decimal("9900"), type="expense", frequency="monthly",
        start_date=date(2026, 8, 1), next_due_date=date(2026, 9, 1),
    )
    db.add(recurring)
    db.commit()
    tx = make_transaction(db, user, food, "9900", recurring_expense_id=recurring.id)
    transaction_service.delete_transaction(db, tx.id)
    db.delete(recurring)
    db.commit()

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)

    assert restored.recurring_expense_id is None
    assert warnings == []


def test_restore_keeps_foreign_amount(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "13500", foreign_currency="USD", foreign_amount=Decimal("10.50"))

    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    restored, _ = transaction_trash_service.restore_deleted(db, tx.id)

    assert (restored.foreign_currency, restored.foreign_amount) == ("USD", Decimal("10.50"))
