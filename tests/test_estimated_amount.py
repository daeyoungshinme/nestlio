"""금액이 매번 다른 반복거래 — 예상 금액으로 적고, 실제 금액을 확인하면 표시가 풀린다."""

from datetime import date
from decimal import Decimal

import pytest

from app.services import recurring_service, transaction_service, transaction_split_service

DAY = date(2026, 8, 5)


def _bill(db, user, category, *, varies=True, **kw):
    recurring_service.create_recurring(
        db, "관리비", category.id, Decimal("200000"), "monthly", DAY, user.id, amount_varies=varies, **kw
    )
    [tx] = recurring_service.generate_due_transactions(db, today=DAY)
    return tx


def test_only_varying_recurring_needs_confirmation(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    fixed = _bill(db, user, rent, varies=False)
    assert (fixed.amount_estimated, transaction_service.list_estimated(db)) == (False, [])

    tx = _bill(db, user, rent)
    assert [t.id for t in transaction_service.list_estimated(db)] == [tx.id]

    confirmed = transaction_service.confirm_amount(db, tx.id, Decimal("187400"))

    assert (confirmed.amount, confirmed.amount_estimated) == (Decimal("187400"), False)
    assert transaction_service.list_estimated(db) == []
    # 예상 금액은 그대로 — 계획이 겨울 난방비 한 번에 흔들리지 않게
    assert {r.amount for r in recurring_service.list_recurring(db)} == {Decimal("200000")}
    with pytest.raises(transaction_service.AmountAlreadyConfirmedError):
        transaction_service.confirm_amount(db, tx.id, Decimal("1"))
    assert transaction_service.confirm_amount(db, 99999, Decimal("1")) is None


def test_confirming_the_same_amount_clears_the_mark(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    tx = _bill(db, user, rent)
    assert transaction_service.confirm_amount(db, tx.id, Decimal("200000")).amount_estimated is False


def test_editing_clears_the_mark_only_when_the_amount_changes(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    tx = _bill(db, user, rent)
    transaction_service.update_transaction(db, tx.id, amount=Decimal("200000"), description="8월 관리비")
    assert tx.amount_estimated is True
    transaction_service.update_transaction(db, tx.id, amount=Decimal("190000"))
    assert tx.amount_estimated is False


def test_splitting_counts_as_confirming(seeded_db):
    db, user, rent, food = seeded_db["db"], seeded_db["user"], seeded_db["rent"], seeded_db["food"]
    tx = _bill(db, user, rent)
    rows = transaction_split_service.split(
        db, tx.id, expected_amount=tx.amount, parts=[transaction_split_service.SplitPart(food.id, Decimal("50000"))]
    )
    assert [row.amount_estimated for row in rows] == [False, False]
