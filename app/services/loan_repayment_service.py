"""대출 상환 거래 → 대출 잔액. 거래에 대출을 연결하면 그달 이자를 뺀 **원금**만큼 잔액을 줄이고, 줄인 금액을 거래의
`loan_principal`에 남겨 수정·삭제·되돌리기가 정확히 되돌린다.

growlio 담보대출은 동기화가 잔액을 덮어쓰므로 연결할 수 없다. 이자는 잔액 × 이율 ÷ 12 추정이라 은행 원장과 조금 다를 수
있다(대출 수정에서 잔액을 고치면 된다). 커밋은 호출자가 한다 — 거래 저장과 한 커밋이어야 잔액이 어긋나지 않는다.
거래 서비스·휴지통·반복거래가 함께 쓰는 말단 모듈이라 그쪽을 import하지 않는다(순환).

**연결만 한 상환**: `loan_id`는 있는데 `loan_principal`이 None이면 잔액에 이미 반영돼 있던 지난 상환이다(`link_past`).
금액을 고치거나 지우고 되살려도 잔액을 건드리지 않는다."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import InvalidInputError, NotFoundError
from app.models.category import Category
from app.models.loan import Loan
from app.models.transaction import Transaction
from app.services.loan_projection_service import grace_left
from app.services.transaction_validation import lock_transactions
from app.utils.dates import month_bounds, shift_month
from app.utils.money import whole_won

_ZERO = Decimal("0")


class InvalidLoanLinkError(InvalidInputError):
    pass


class LoanLinkTargetNotFoundError(NotFoundError):
    pass


def link_allowed(category: Category | None, type_: str) -> bool:
    """대출 상환은 저축이 아닌 지출에만."""
    return type_ == "expense" and category is not None and not category.is_savings


def is_linkable(loan: Loan | None) -> bool:
    """새로 연결할 수 있는 대출인지 — 활성·직접 등록·이자율 있음."""
    return loan is not None and loan.is_active and loan.growlio_account_id is None and loan.interest_rate is not None


def validate_link(db: Session, category_id: int, type_: str, loan_id: int | None, *, new_link: bool = True) -> None:
    """이미 연결된 거래를 고치는 것(`new_link=False`)은 그 사이 비활성이 된 대출이어도 된다(계좌·카드와 같은 규칙)."""
    if loan_id is None:
        return
    if not link_allowed(db.get(Category, category_id), type_):
        raise InvalidLoanLinkError("대출은 저축이 아닌 지출에만 연결할 수 있습니다.")
    loan = db.get(Loan, loan_id)
    if loan is None or (new_link and not loan.is_active):
        raise InvalidLoanLinkError("대출을 찾을 수 없습니다.")
    if not new_link:
        return
    if loan.growlio_account_id is not None:
        raise InvalidLoanLinkError("growlio에서 가져온 대출은 동기화로 잔액이 바뀌어서 연결할 수 없습니다.")
    if loan.interest_rate is None:
        raise InvalidLoanLinkError("대출의 이자율을 먼저 입력해 주세요. 이자를 뺀 원금만큼 잔액을 줄입니다.")


def _lock_loan(db: Session, loan_id: int) -> Loan:
    """두 사람이 같은 대출의 상환을 동시에 적어도 잔액이 어긋나지 않게 잠근 뒤 다시 읽는다."""
    db.flush()
    db.execute(select(Loan.id).where(Loan.id == loan_id).with_for_update())
    return db.get(Loan, loan_id, populate_existing=True)


def _interest_paid_this_month(db: Session, tx: Transaction) -> Decimal:
    start, end = month_bounds(tx.transaction_date)
    paid = (
        # 연결만 한 상환은 원금을 모르므로 전부 이자로 본다 — 같은 달 이자를 두 번 빼지 않게
        db.query(func.sum(Transaction.amount - func.coalesce(Transaction.loan_principal, 0)))
        .filter(
            Transaction.loan_id == tx.loan_id,
            Transaction.id != tx.id,
            Transaction.transaction_date.between(start, end),
        )
        .scalar()
    )
    return Decimal(paid or 0)


def _interest_only(loan: Loan, on: date) -> bool:
    """`on`이 든 달의 상환이 이자만 내는 회차인지 — 만기일시, 또는 거치 중(거치 기간을 모르면 거치 중으로 본다).
    `grace_left`는 그달 뒤로 남은 회차를 세므로 한 달 전 기준으로 묻는다."""
    if loan.repayment_method == "bullet":
        return True
    return grace_left(loan, shift_month(on, -1)) != 0


def apply(db: Session, tx: Transaction) -> None:
    """`tx.loan_id`의 잔액을 이 상환의 원금만큼 줄이고 `tx.loan_principal`에 적는다. 같은 달에 이미 낸 이자는 다시 빼지
    않는다 — 정기 상환 뒤 같은 달에 더 갚은 돈은 전부 원금이다. 이자만 내는 회차(만기일시·거치 중)는 월납입금액까지를
    이자로 본다 — 날수에 따라 이자가 조금 달라도 원금이 줄지 않게."""
    loan = _lock_loan(db, tx.loan_id)
    interest = whole_won(loan.balance * (loan.interest_rate or _ZERO) / 100 / 12)
    if _interest_only(loan, tx.transaction_date):
        interest = max(interest, loan.monthly_payment)
    interest = max(interest - _interest_paid_this_month(db, tx), _ZERO)
    tx.loan_principal = min(max(tx.amount - interest, _ZERO), max(loan.balance, _ZERO))
    loan.balance -= tx.loan_principal


def revert(db: Session, loan_id: int, principal: Decimal | None) -> None:
    """상환을 지우거나 고칠 때 줄였던 원금을 되돌린다."""
    _lock_loan(db, loan_id).balance += principal or _ZERO


def reapply(db: Session, tx: Transaction) -> None:
    """지운 상환을 되살릴 때 — 이자를 다시 계산하지 않고 지울 때의 원금을 그대로 뺀다(남은 잔액까지만). 연결만 한
    상환은 그대로 둔다."""
    if tx.loan_principal is None:
        return
    loan = _lock_loan(db, tx.loan_id)
    tx.loan_principal = min(tx.loan_principal, max(loan.balance, _ZERO))
    loan.balance -= tx.loan_principal


def link_past(db: Session, loan_id: int, transaction_ids: list[int]) -> int:
    """이미 잔액에 반영된 지난 상환 거래들을 대출에 **연결만** 한다(잔액 그대로, `loan_principal`은 None). 연말정산처럼 그해
    갚은 돈을 세는 화면이 지난 거래도 보게 하는 용도다. 이미 이 대출에 연결된 거래는 건너뛰고, 하나라도 연결할 수 없으면
    아무것도 바꾸지 않는다. 잔액을 계산하지 않으므로 이자율은 없어도 된다."""
    loan = db.get(Loan, loan_id)
    if loan is None or not loan.is_active:
        raise LoanLinkTargetNotFoundError("대출을 찾을 수 없습니다.")
    if loan.growlio_account_id is not None:
        raise InvalidLoanLinkError("growlio에서 가져온 대출에는 상환 거래를 연결할 수 없습니다.")
    unique_ids = list(dict.fromkeys(transaction_ids))
    lock_transactions(db, unique_ids)
    transactions = db.query(Transaction).filter(Transaction.id.in_(unique_ids)).populate_existing().all()
    if len(transactions) != len(unique_ids):
        raise LoanLinkTargetNotFoundError("거래 중 일부를 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")
    linking = [tx for tx in transactions if tx.loan_id != loan_id]
    for tx in linking:
        if not link_allowed(tx.category, tx.type) or tx.amount <= 0:
            raise InvalidLoanLinkError("대출은 저축·환불이 아닌 지출에만 연결할 수 있습니다.")
        if tx.loan_id is not None:
            raise InvalidLoanLinkError("이미 다른 대출에 연결된 거래가 있습니다. 거래를 열어 먼저 바꿔 주세요.")
    for tx in linking:
        tx.loan_id, tx.loan_principal = loan_id, None
    db.commit()
    return len(linking)
