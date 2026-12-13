"""대출 상환 거래 → 잔액 — 이자를 뺀 원금만 줄고, 수정·삭제·되돌리기가 정확히 따라온다."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.loan import Loan
from app.models.transaction import Transaction
from app.services import (
    loan_repayment_service,
    loan_service,
    recurring_service,
    transaction_service,
    transaction_trash_service,
)
from app.services.loan_repayment_service import InvalidLoanLinkError, LoanLinkTargetNotFoundError

D = Decimal


def _loan(db, **kw) -> Loan:
    defaults = {"name": "전세자금대출", "balance": D("12000000"), "monthly_payment": D("0"), "interest_rate": D("6")}
    loan = Loan(**{**defaults, **kw})
    db.add(loan)
    db.commit()
    return loan


def _pay(seeded_db, loan, amount="1000000", day=date(2026, 12, 5), **kw) -> Transaction:
    return transaction_service.create_transaction(
        seeded_db["db"], user_id=seeded_db["user"].id, category_id=seeded_db["rent"].id, type_="expense",
        amount=D(amount), transaction_date=day, loan_id=loan.id, **kw,
    )


def _balance(db, loan) -> Decimal:
    db.expire_all()
    return db.get(Loan, loan.id).balance


def test_repayment_reduces_balance_by_principal_only(seeded_db):
    loan = _loan(seeded_db["db"])
    tx = _pay(seeded_db, loan)
    # 월 이자 12,000,000 × 6% ÷ 12 = 60,000
    assert tx.loan_principal == D("940000")
    assert _balance(seeded_db["db"], loan) == D("11060000")


def test_extra_payment_in_same_month_is_all_principal(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    _pay(seeded_db, loan)
    assert _pay(seeded_db, loan, "500000", date(2026, 12, 20)).loan_principal == D("500000")
    # 다음 달엔 줄어든 잔액의 이자를 다시 낸다: 10,560,000 × 0.5% = 52,800
    assert _pay(seeded_db, loan, "500000", date(2027, 1, 5)).loan_principal == D("447200")
    assert _balance(db, loan) == D("10112800")


def test_principal_never_goes_below_zero_or_past_balance(seeded_db):
    db = seeded_db["db"]
    big = _loan(db)
    assert _pay(seeded_db, big, "10000").loan_principal == 0
    small = _loan(db, balance=D("100000"))
    assert _pay(seeded_db, small, "1000000").loan_principal == D("100000")
    assert _balance(db, big) == D("12000000")
    assert _balance(db, small) == 0


def test_interest_only_loans_treat_monthly_payment_as_interest(seeded_db):
    loan = _loan(seeded_db["db"], repayment_method="bullet", monthly_payment=D("62000"))
    assert _pay(seeded_db, loan, "62000").loan_principal == 0
    # 같은 달의 나머지는 중도상환
    assert _pay(seeded_db, loan, "1000000", date(2026, 12, 20)).loan_principal == D("1000000")


def test_update_amount_loan_and_unlink(seeded_db):
    db = seeded_db["db"]
    loan, other = _loan(db), _loan(db, name="신용대출", interest_rate=D("0"))
    tx = _pay(seeded_db, loan)

    def update(**fields):
        transaction_service.update_transaction(db, tx.id, **fields)

    update(amount=D("560000"))
    assert _balance(db, loan) == D("11500000")
    update(description="메모만")
    assert _balance(db, loan) == D("11500000")
    update(loan_id=other.id)
    assert (_balance(db, loan), _balance(db, other)) == (D("12000000"), D("11440000"))
    update(loan_id=None)
    assert _balance(db, other) == D("12000000")
    assert db.get(Transaction, tx.id).loan_principal is None


def test_changing_to_savings_without_loan_field_unlinks(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    tx = _pay(seeded_db, loan)
    seeded_db["food"].is_savings = True
    db.commit()
    transaction_service.update_transaction(db, tx.id, category_id=seeded_db["food"].id)
    assert db.get(Transaction, tx.id).loan_id is None
    assert _balance(db, loan) == D("12000000")


def test_delete_and_restore_round_trip(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    tx_id = _pay(seeded_db, loan).id
    transaction_service.delete_transaction(db, tx_id)
    assert _balance(db, loan) == D("12000000")
    restored, warnings = transaction_trash_service.restore_deleted(db, tx_id)
    assert (restored.loan_id, restored.loan_principal, warnings) == (loan.id, D("940000"), [])
    assert _balance(db, loan) == D("11060000")


def test_restore_after_loan_deactivated_drops_link(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    tx_id = _pay(seeded_db, loan).id
    transaction_service.delete_transaction(db, tx_id)
    loan_service.deactivate_loan(db, loan.id)
    restored, warnings = transaction_trash_service.restore_deleted(db, tx_id)
    assert (restored.loan_id, restored.loan_principal) == (None, None)
    assert len(warnings) == 1
    assert _balance(db, loan) == D("12000000")


def test_bulk_delete_restores_every_principal(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    ids = [_pay(seeded_db, loan).id, _pay(seeded_db, loan, "300000", date(2026, 12, 9)).id]
    transaction_service.bulk_delete_transactions(db, ids, keep_snapshots=False)
    assert _balance(db, loan) == D("12000000")


@pytest.mark.parametrize(
    "loan_fields",
    [{"is_active": False}, {"interest_rate": None}, {"growlio_account_id": "g-1"}],
)
def test_unlinkable_loans_are_rejected(seeded_db, loan_fields):
    loan = _loan(seeded_db["db"], **loan_fields)
    with pytest.raises(InvalidLoanLinkError):
        _pay(seeded_db, loan)


def test_income_and_savings_cannot_link(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    saving = Category(name="적금", kind="expense", type="fixed", color="#000000", is_savings=True)
    db.add(saving)
    db.commit()
    for category, type_ in ((seeded_db["salary"], "income"), (saving, "expense")):
        with pytest.raises(InvalidLoanLinkError):
            transaction_service.create_transaction(
                db, user_id=seeded_db["user"].id, category_id=category.id, type_=type_, amount=D("1"),
                transaction_date=date(2026, 12, 5), loan_id=loan.id,
            )


def _recurring(seeded_db, loan):
    return recurring_service.create_recurring(
        seeded_db["db"], name="대출 상환", category_id=seeded_db["rent"].id, amount=D("1000000"), frequency="monthly",
        start_date=date(2026, 11, 5), created_by=seeded_db["user"].id, loan_id=loan.id,
    )


def test_recurring_generation_reduces_balance_each_month(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    _recurring(seeded_db, loan)
    created = recurring_service.generate_due_transactions(db, today=date(2026, 12, 12))
    # 둘째 달 이자는 11,060,000 × 0.5% = 55,300
    assert [tx.loan_principal for tx in created] == [D("940000"), D("944700")]
    assert _balance(db, loan) == D("10115300")


def test_recurring_generation_survives_unlinkable_loan(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    recurring = _recurring(seeded_db, loan)
    loan.interest_rate = None
    db.commit()
    created = recurring_service.generate_due_transactions(db, today=date(2026, 11, 5))
    assert [tx.loan_id for tx in created] == [None]
    # 연결은 남아 있어 다른 칸은 고칠 수 있다
    updated = recurring_service.update_recurring(db, recurring.id, today=date(2026, 11, 6), loan_id=loan.id, name="이름")
    assert updated.loan_id == loan.id


def test_update_loan_without_balance_keeps_it(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    _pay(seeded_db, loan)
    loan_service.update_loan(db, loan.id, "새 이름", None, D("0"), None, None, D("6"), None)
    assert _balance(db, loan) == D("11060000")


def test_grace_loan_switches_to_principal_after_grace(seeded_db):
    # 2026-12 실행, 거치 2개월 — 2027-01·02는 이자만, 03부터 원금
    loan = _loan(
        seeded_db["db"], repayment_method="grace_period", monthly_payment=D("62000"), term_months=24, grace_months=2,
        origination_year_month="2026-12",
    )
    assert _pay(seeded_db, loan, "62000", date(2027, 2, 5)).loan_principal == 0
    assert _pay(seeded_db, loan, "560000", date(2027, 3, 5)).loan_principal == D("500000")


def _plain(seeded_db, amount="500000", day=date(2026, 5, 5), **kw) -> Transaction:
    return transaction_service.create_transaction(
        seeded_db["db"], user_id=seeded_db["user"].id, category_id=seeded_db["rent"].id, type_="expense",
        amount=D(amount), transaction_date=day, **kw,
    )


def test_link_past_never_touches_the_balance(seeded_db):
    db = seeded_db["db"]
    loan = _loan(db, interest_rate=None)  # 잔액을 계산하지 않으므로 이자율이 없어도 된다
    tx, other = _plain(seeded_db), _plain(seeded_db)
    assert loan_repayment_service.link_past(db, loan.id, [tx.id, other.id, tx.id]) == 2
    assert loan_repayment_service.link_past(db, loan.id, [tx.id]) == 0
    assert (tx.loan_id, tx.loan_principal) == (loan.id, None)

    # 금액을 고치고, 지웠다 되살려도 잔액 그대로
    transaction_service.update_transaction(db, tx.id, amount=D("700000"), loan_id=loan.id)
    assert db.get(Transaction, tx.id).loan_principal is None
    tx_id = tx.id
    transaction_service.delete_transaction(db, tx_id)
    restored, _ = transaction_trash_service.restore_deleted(db, tx_id)
    assert (restored.loan_id, restored.loan_principal) == (loan.id, None)
    transaction_service.update_transaction(db, other.id, loan_id=None)
    assert _balance(db, loan) == D("12000000")


def test_moving_a_linked_only_repayment_to_another_loan_is_a_normal_repayment(seeded_db):
    db = seeded_db["db"]
    first, second = _loan(db), _loan(db)
    tx = _plain(seeded_db, "1000000")
    loan_repayment_service.link_past(db, first.id, [tx.id])
    transaction_service.update_transaction(db, tx.id, loan_id=second.id)
    assert (_balance(db, first), _balance(db, second)) == (D("12000000"), D("11060000"))


def test_extra_payment_after_a_linked_only_repayment_does_not_pay_interest_twice(seeded_db):
    db, loan = seeded_db["db"], _loan(seeded_db["db"])
    tx = _plain(seeded_db, "1000000", date(2026, 12, 5))
    loan_repayment_service.link_past(db, loan.id, [tx.id])
    assert _pay(seeded_db, loan, "300000", date(2026, 12, 20)).loan_principal == D("300000")


def test_link_past_is_all_or_nothing(seeded_db):
    db = seeded_db["db"]
    loan, other = _loan(db), _loan(db)
    ok, linked = _plain(seeded_db), _pay(seeded_db, other)
    with pytest.raises(InvalidLoanLinkError):
        loan_repayment_service.link_past(db, loan.id, [ok.id, linked.id])
    with pytest.raises(LoanLinkTargetNotFoundError):
        loan_repayment_service.link_past(db, loan.id, [ok.id, 99999])
    db.rollback()
    db.expire_all()
    assert db.get(Transaction, ok.id).loan_id is None
    growlio = _loan(db, growlio_account_id="g1")
    with pytest.raises(InvalidLoanLinkError):
        loan_repayment_service.link_past(db, growlio.id, [ok.id])
    income = transaction_service.create_transaction(
        db, user_id=seeded_db["user"].id, category_id=seeded_db["salary"].id, type_="income", amount=D("1"),
        transaction_date=date(2026, 5, 5),
    )
    with pytest.raises(InvalidLoanLinkError):
        loan_repayment_service.link_past(db, loan.id, [income.id])
