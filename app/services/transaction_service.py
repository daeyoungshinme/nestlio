import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants.payment_methods import PAYMENT_METHOD_BY_CARD_TYPE
from app.errors import ConflictError, InvalidInputError
from app.models.account import Account
from app.models.category import Category
from app.models.growlio_push_queue import GrowlioPushQueue
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import (
    card_service,
    growlio_push_service,
    loan_repayment_service,
    savings_product_service,
    tag_service,
    transaction_refund_service,
    transaction_report_service,
    transaction_trash_service,
    user_service,
)
from app.services.transaction_validation import (
    lock_transactions,
    project_item_allowed,
    validate_category_kind,
    validate_project_item,
    validate_savings_link,
)
from app.utils.dates import month_bounds
from app.utils.money import format_won

# 검색(q)만 주고 기간을 안 주면 "전체 기간" 합계를 낸다 — 하한을 이 앱에 거래가 있을 리 없는
# 먼 과거로 잡아 사실상 무한 하한처럼 쓴다.
_ALL_TIME_START = date(2000, 1, 1)
# 검색 모드(기간 미지정)의 목록엔 미래 날짜 거래도 포함되므로 합계도 상한을 두지 않는다.
_ALL_TIME_END = date(9999, 12, 31)
# 기간 없이 검색하면(전체 기간) 최근 이만큼만 돌려준다 — 몇 년 치 거래를 한 응답으로 내려보내지 않게. 합계는 전체를 센다.
SEARCH_ALL_LIMIT = 500


class InvalidTransactionReferenceError(InvalidInputError):
    pass


class AmountAlreadyConfirmedError(ConflictError):
    pass


def validate_references(
    db: Session,
    account_id: int | None,
    savings_product_id: int | None,
    owner_user_id: uuid.UUID | None,
    *,
    new_account: bool = True,
    new_product: bool = True,
    current_owner: uuid.UUID | None = None,
) -> None:
    """없는 id를 거른다(Postgres는 FK 위반으로 500을 낸다). **새로 지정하는** 계좌·저축상품은 활성이어야 한다 —
    비활성 항목은 잔액·순자산 집계에서 빠져 그 돈이 사라진다. 지난 거래를 고칠 때 그대로 돌아오는 값(`new_*=False`,
    `current_owner`와 같은 소유자)은 통과시킨다. 제거된 배우자를 **새로** 소유자로 지정하는 것은 막는다(계획 항목·계좌와 같은
    `user_service.validate_owner` — 남기면 부부별 합계에 제거된 사람 줄이 생긴다)."""
    if account_id is not None:
        account = db.get(Account, account_id)
        if account is None or (new_account and not account.is_active):
            raise InvalidTransactionReferenceError("계좌를 찾을 수 없습니다.")
    if savings_product_id is not None:
        product = db.get(SavingsProduct, savings_product_id)
        if product is None or (new_product and not product.is_active):
            raise InvalidTransactionReferenceError("저축상품을 찾을 수 없습니다.")
    if owner_user_id is not None and owner_user_id != current_owner and user_service.get_active_user(db, owner_user_id) is None:
        raise InvalidTransactionReferenceError("소유자를 찾을 수 없습니다.")


def apply_card(db: Session, card_id: int) -> tuple[int | None, str]:
    """새로 지정한 결제카드 → 거래에 저장할 (account_id, payment_method). 클라이언트가 보낸 계좌·결제수단보다
    우선한다 — 가계부 화면·CSV 가져오기 어디서 넣든 카드의 결제계좌로 잔액이 빠지게."""
    card = card_service.get_active_card(db, card_id)
    return card.payment_account_id, PAYMENT_METHOD_BY_CARD_TYPE[card.card_type]


def create_transaction(
    db: Session,
    *,
    user_id: uuid.UUID,
    category_id: int,
    type_: str,
    amount: Decimal,
    transaction_date: date,
    description: str | None = None,
    payment_method: str | None = None,
    recurring_expense_id: int | None = None,
    account_id: int | None = None,
    savings_product_id: int | None = None,
    card_id: int | None = None,
    expense_project_item_id: int | None = None,
    loan_id: int | None = None,
    owner_user_id: uuid.UUID | None = None,
    bearer_token: str | None = None,
    source: str = "manual",
    tags: list[str] | None = None,
    amount_estimated: bool = False,
    foreign_currency: str | None = None,
    foreign_amount: Decimal | None = None,
) -> Transaction:
    validate_category_kind(db, category_id, type_)
    validate_savings_link(db, category_id, type_, savings_product_id)
    validate_project_item(db, category_id, type_, expense_project_item_id)
    loan_repayment_service.validate_link(db, category_id, type_, loan_id)
    # 카드가 있으면 계좌는 카드의 결제계좌로 덮인다 — 버려질 클라이언트 계좌(낡은 비활성 id 등)로 400을 내지 않게
    # 카드를 먼저 적용하고 계좌 검사는 카드가 없을 때만 한다.
    if card_id is not None:
        account_id, payment_method = apply_card(db, card_id)
    validate_references(db, None if card_id is not None else account_id, savings_product_id, owner_user_id)
    tx = Transaction(
        user_id=user_id,
        category_id=category_id,
        type=type_,
        amount=amount,
        transaction_date=transaction_date,
        description=description,
        payment_method=payment_method,
        recurring_expense_id=recurring_expense_id,
        account_id=account_id,
        savings_product_id=savings_product_id,
        card_id=card_id,
        expense_project_item_id=expense_project_item_id,
        loan_id=loan_id,
        owner_user_id=owner_user_id,
        source=source,
        amount_estimated=amount_estimated,
        foreign_currency=foreign_currency,
        foreign_amount=foreign_amount,
        tags=tag_service.resolve_tags(db, tags or []),
    )
    db.add(tx)
    # 거래 저장·저축상품 잔액 조정·growlio 큐 행은 한 커밋으로 묶는다 — 따로 커밋하면 뒤쪽이 실패했을 때
    # 거래만 남고 current_balance가 어긋나거나 growlio 반영이 빠진다. 실제 전송은 되돌릴 수 없는 외부 호출이라 커밋 뒤에.
    pushes = []
    if savings_product_id is not None:
        db.flush()  # 큐 행에 transaction_id를 남기려면 id가 필요하다
        savings_product_service.adjust_balance(db, savings_product_id, amount)
        pushes.append(
            growlio_push_service.stage(db, savings_product_id, "DEPOSIT", amount, transaction_date, transaction_id=tx.id)
        )
    if loan_id is not None:
        loan_repayment_service.apply(db, tx)
    db.commit()
    db.refresh(tx)
    growlio_push_service.send_staged_for(db, tx, pushes, bearer_token, caller_id=user_id)
    return tx


def _apply_refund_rules(db: Session, tx: Transaction, fields: dict, new_tags: list | None) -> None:
    """수정에서 환불이 지켜야 할 것. 환불을 고칠 때: 화면은 금액을 양수로 보내므로 부호를 여기서 붙이고, 지출(저축 제외)로
    남아야 하며 원 거래 금액을 넘을 수 없다. 환불이 달린 원 거래를 고칠 때: 환불 합보다 작게 줄이거나 수입·저축으로
    바꿀 수 없고, 날짜는 가장 이른 환불 뒤로 옮길 수 없으며, 따라가는 칸(`FOLLOWED_FIELDS`)은 같은 값이던 환불도
    함께 옮긴다. 연결된 환불은 그 칸을 원 거래와 다르게 바꿀 수 없다. 태그(`new_tags`, None이면 그대로)도 같다."""
    refund = transaction_refund_service.is_refund(tx)
    refunded = Decimal("0") if refund else transaction_refund_service.refunded_total(db, tx.id)
    if not refund and refunded == 0:
        return
    category = db.get(Category, fields.get("category_id", tx.category_id))
    if fields.get("type", tx.type) != "expense" or category.is_savings:
        raise transaction_refund_service.RefundNotAllowedError(
            "환불 내역은 지출(저축 제외)로만 둘 수 있습니다."
            if refund
            else "환불이 기록된 지출은 수입이나 저축으로 바꿀 수 없습니다. 환불을 먼저 지워 주세요."
        )
    if refund:
        original = db.get(Transaction, tx.refund_of_id) if tx.refund_of_id is not None else None
        if original is not None:
            transaction_refund_service.ensure_follows_original(tx, original, fields)
            if new_tags is not None:
                transaction_refund_service.ensure_tags_follow_original(tx, original, new_tags)
            if fields.get("transaction_date", tx.transaction_date) != tx.transaction_date:
                transaction_refund_service.ensure_not_before_original(original, fields["transaction_date"])
        if "amount" not in fields:
            return
        amount = abs(fields["amount"])
        if amount == 0:
            raise transaction_refund_service.InvalidRefundAmountError("환불 금액은 0원보다 커야 합니다.")
        fields["amount"] = -amount
        if original is not None:
            transaction_refund_service.ensure_within_original(db, original, amount, exclude_id=tx.id)
        return
    if fields.get("amount", tx.amount) < refunded:
        raise transaction_refund_service.RefundExceedsOriginalError(
            f"이미 {format_won(refunded)}을 환불로 기록해서 그보다 작게 바꿀 수 없습니다."
        )
    if fields.get("transaction_date", tx.transaction_date) != tx.transaction_date:
        transaction_refund_service.ensure_not_after_refunds(db, tx.id, fields["transaction_date"])
    for field in transaction_refund_service.FOLLOWED_FIELDS:
        transaction_refund_service.follow_original(
            db, tx.id, field, getattr(tx, field), fields.get(field, getattr(tx, field))
        )
    if new_tags is not None:
        transaction_refund_service.follow_original_tags(db, tx.id, list(tx.tags), new_tags)


def update_transaction(
    db: Session, tx_id: int, bearer_token: str | None = None, caller_id: uuid.UUID | None = None, **fields
) -> Transaction | None:
    # 환불이면 원 거래도 함께 잠근다 — 원 금액·다른 환불과의 합을 보고 저장하기 때문.
    refund_of_id = db.query(Transaction.refund_of_id).filter(Transaction.id == tx_id).scalar()
    lock_transactions(db, [tx_id] if refund_of_id is None else [tx_id, refund_of_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        return None
    new_type = fields.get("type", tx.type)
    new_category_id = fields.get("category_id", tx.category_id)
    new_savings_product_id = fields.get("savings_product_id", tx.savings_product_id)
    validate_category_kind(db, new_category_id, new_type)
    validate_savings_link(db, new_category_id, new_type, new_savings_product_id)
    if "expense_project_item_id" in fields:
        new_item_id = fields["expense_project_item_id"]
        validate_project_item(
            db, new_category_id, new_type, new_item_id, new_item=new_item_id != tx.expense_project_item_id
        )
    elif not project_item_allowed(db.get(Category, new_category_id), new_type):
        # 이 칸을 모르는 옛 화면이 수입·저축으로 바꾼 경우 — 고칠 방법이 없는 400 대신 연결만 푼다.
        fields["expense_project_item_id"] = None
    if "loan_id" in fields:
        loan_repayment_service.validate_link(
            db, new_category_id, new_type, fields["loan_id"], new_link=fields["loan_id"] != tx.loan_id
        )
    elif not loan_repayment_service.link_allowed(db.get(Category, new_category_id), new_type):
        fields["loan_id"] = None  # 묶음 항목과 같은 이유
    new_account_id = fields.get("account_id", tx.account_id)
    new_card_id = fields.get("card_id", tx.card_id)
    validate_references(
        db,
        # 카드가 있으면 아래에서 계좌를 카드 기준으로 덮으므로 보낸 계좌는 검사하지 않는다(create_transaction과 같음)
        None if new_card_id is not None else new_account_id,
        new_savings_product_id,
        fields.get("owner_user_id", tx.owner_user_id),
        new_account=new_account_id != tx.account_id,
        new_product=new_savings_product_id != tx.savings_product_id,
        current_owner=tx.owner_user_id,
    )
    if new_card_id is not None and new_card_id != tx.card_id:
        fields["account_id"], fields["payment_method"] = apply_card(db, new_card_id)
    elif new_card_id is not None:
        # 카드가 그대로면 저장된 계좌·결제수단을 유지한다 — 그 뒤 카드의 결제계좌를 바꿨어도 지난 거래는
        # 실제로 나간 계좌에 남아야 하고, 비활성화한 카드의 거래도 메모 등은 고칠 수 있어야 한다.
        fields["account_id"], fields["payment_method"] = tx.account_id, tx.payment_method

    # 태그는 칼럼이 아니라 연결 표라 따로 다룬다 — 생략(None)이면 그대로 둔다(옛 화면이 태그를 지우지 않게)
    tag_names = fields.pop("tags", None)
    new_tags = tag_service.resolve_tags(db, tag_names) if tag_names is not None else None
    _apply_refund_rules(db, tx, fields, new_tags)

    if fields.get("amount", tx.amount) != tx.amount:
        fields.setdefault("amount_estimated", False)  # 금액을 직접 고쳤으면 더는 예상 금액이 아니다
    old_amount = tx.amount
    old_savings_product_id = tx.savings_product_id
    old_transaction_date = tx.transaction_date
    old_loan_id, old_loan_principal = tx.loan_id, tx.loan_principal
    for key, value in fields.items():
        setattr(tx, key, value)
    if new_tags is not None:
        tx.tags = new_tags

    # 라우터는 수정 폼의 모든 필드를 보내므로, 메모만 고쳐도 아래 -old/+new 잔액조정과 growlio
    # 출금+입금 한 쌍이 나간다(growlio 원장에 의미 없는 내역이 쌓이고, 반쪽 실패 시 잔액이 어긋남).
    # 저축 연동에 영향을 주는 값이 그대로면 건너뛴다.
    savings_changed = (tx.savings_product_id, tx.amount, tx.transaction_date) != (
        old_savings_product_id,
        old_amount,
        old_transaction_date,
    )
    # 잔액 조정·growlio 큐 행도 거래 수정과 같은 커밋에 넣는다(create_transaction 주석 참고).
    pushes = []
    if savings_changed:
        if old_savings_product_id is not None:
            savings_product_service.adjust_balance(db, old_savings_product_id, -old_amount)
            pushes.append(
                growlio_push_service.stage(
                    db, old_savings_product_id, "WITHDRAWAL", old_amount, old_transaction_date,
                    transaction_id=tx.id, transaction_created_at=tx.created_at,
                )
            )
        if new_savings_product_id is not None:
            savings_product_service.adjust_balance(db, new_savings_product_id, tx.amount)
            pushes.append(
                growlio_push_service.stage(
                    db, new_savings_product_id, "DEPOSIT", tx.amount, tx.transaction_date, transaction_id=tx.id
                )
            )
    # 대출이나 금액이 그대로면 잔액을 건드리지 않는다 — 메모만 고쳐도 이자가 지금 잔액으로 다시 계산되지 않게.
    # 연결만 한 지난 상환(loan_principal None)은 금액을 고쳐도 잔액을 건드리지 않는다.
    link_only = old_loan_id is not None and tx.loan_id == old_loan_id and old_loan_principal is None
    if (tx.loan_id, tx.amount) != (old_loan_id, old_amount) and not link_only:
        if old_loan_id is not None:
            loan_repayment_service.revert(db, old_loan_id, old_loan_principal)
            tx.loan_principal = None
        if tx.loan_id is not None:
            loan_repayment_service.apply(db, tx)
    db.commit()
    db.refresh(tx)
    growlio_push_service.send_staged_for(db, tx, pushes, bearer_token, caller_id)
    return tx


def get_transaction(db: Session, tx_id: int) -> Transaction | None:
    return db.get(Transaction, tx_id)


def list_estimated(db: Session) -> list[Transaction]:
    """금액이 매번 다른 반복거래가 예상 금액으로 적어 두고 아직 확인하지 않은 거래(오래된 것부터)."""
    return (
        db.query(Transaction)
        .filter(Transaction.amount_estimated.is_(True))
        .order_by(Transaction.transaction_date, Transaction.id)
        .all()
    )


def confirm_amount(
    db: Session, tx_id: int, amount: Decimal, bearer_token: str | None = None, caller_id: uuid.UUID | None = None
) -> Transaction | None:
    """예상 금액으로 적힌 거래의 실제 금액을 적는다(같아도 된다). 이미 확인했으면 409 — 배우자가 먼저 적은 금액을 낡은
    화면이 덮지 않게. 없는 거래면 None(404)."""
    lock_transactions(db, [tx_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        return None
    if not tx.amount_estimated:
        raise AmountAlreadyConfirmedError("이미 금액을 확인한 내역이에요. 새로고침해 주세요.")
    return update_transaction(db, tx_id, bearer_token, caller_id, amount=amount, amount_estimated=False)


def _stage_delete(
    db: Session, tx: Transaction, deleted_by_id: uuid.UUID | None = None, *, keep_snapshot: bool = True
) -> GrowlioPushQueue | None:
    """커밋하지 않고 삭제·저축잔액·대출잔액 롤백·growlio 출금 큐 행·되돌리기 스냅샷(`keep_snapshot`)만 세션에 올린다. 큐 행은
    삭제와 같은 커밋으로 남고 전송은 커밋 뒤에 한다 — 먼저 보내고 삭제가 실패하면 growlio만 빠진다. 큐 행은 거래와
    FK로 묶이지 않아 거래가 지워져도 남는다."""
    if keep_snapshot:
        transaction_trash_service.stage_snapshot(db, tx, deleted_by_id)
    row = None
    if tx.savings_product_id is not None:
        savings_product_service.adjust_balance(db, tx.savings_product_id, -tx.amount)
        row = growlio_push_service.stage(
            db, tx.savings_product_id, "WITHDRAWAL", tx.amount, tx.transaction_date,
            transaction_id=tx.id, transaction_created_at=tx.created_at,
        )
    if tx.loan_id is not None:
        loan_repayment_service.revert(db, tx.loan_id, tx.loan_principal)
    db.delete(tx)
    return row


def delete_transaction(
    db: Session, tx_id: int, bearer_token: str | None = None, caller_id: uuid.UUID | None = None
) -> bool:
    lock_transactions(db, [tx_id])
    tx = db.get(Transaction, tx_id)
    if tx is None:
        return False
    pushes = [_stage_delete(db, tx, caller_id)]
    db.commit()
    growlio_push_service.send_staged_for(db, tx, pushes, bearer_token, caller_id)
    return True


class BulkDeleteResult(NamedTuple):
    deleted: int
    failed: list[int]
    refunds_deleted: int = 0


def bulk_delete_transactions(
    db: Session,
    tx_ids: list[int],
    bearer_token: str | None = None,
    caller_id: uuid.UUID | None = None,
    *,
    keep_snapshots: bool = True,
) -> BulkDeleteResult:
    """가져오기 되돌리기 등에서 여러 건을 한 번에 지울 때 쓴다. `keep_snapshots=False`면 되돌리기 스냅샷을 남기지
    않는다(가져오기 되돌리기 — 방금 올린 파일을 다시 올리면 돌아오고, 남기면 수백 건이 지운 거래 목록을 덮는다).
    그때 지울 거래에 연결된 환불(목록에 없는 것)도 함께 지운다 — 남기면 원 거래 없이 지출 합계만 줄이고, 같은
    파일을 다시 올리면 같은 지출을 또 환불할 수 있다. 환불은 손으로 적은 것이라 스냅샷을 남겨 되살릴 수 있게
    한다(`refunds_deleted`). 단건 삭제와 같은 저축잔액 롤백·growlio 큐 행을
    전부 세션에 올린 뒤 **한 번에 커밋**한다 — 중간에 DB 오류가 나면 아무것도 지워지지 않는다(행마다
    커밋하던 시절엔 앞쪽 일부만 지워진 채 남았다). 존재하지 않는 id만 실패 목록으로 돌려주고 나머지는
    지운다(그 경우의 부분 성공은 의도된 동작). growlio 출금은 커밋 후 best-effort로 보내고, 한 건이라도 실패하면
    나머지는 큐에 남긴다."""
    unique_ids = list(dict.fromkeys(tx_ids))
    refund_ids: list[int] = []
    if not keep_snapshots and unique_ids:
        targets = set(unique_ids)
        refund_ids = [
            rid
            for rid in db.scalars(select(Transaction.id).where(Transaction.refund_of_id.in_(unique_ids)))
            if rid not in targets
        ]
    lock_transactions(db, unique_ids + refund_ids)
    if not keep_snapshots and unique_ids:
        # 조회와 잠금 사이에 새로 적힌 환불 — 원 거래를 잠근 뒤라 더 생기지 않는다(환불 기록은 원 거래부터 잠근다).
        late = [
            rid
            for rid in db.scalars(select(Transaction.id).where(Transaction.refund_of_id.in_(unique_ids)))
            if rid not in targets and rid not in refund_ids
        ]
        if late:
            lock_transactions(db, late)
            refund_ids += late
    found = {tx.id: tx for tx in db.query(Transaction).filter(Transaction.id.in_(unique_ids))} if unique_ids else {}
    deleted = [found[tx_id] for tx_id in unique_ids if tx_id in found]
    refunds = (
        db.query(Transaction)
        .filter(Transaction.id.in_(refund_ids), Transaction.refund_of_id.in_(unique_ids))
        .populate_existing()
        .all()
        if refund_ids
        else []
    )
    try:
        # 환불을 먼저 — 스냅샷에 원 거래 연결이 남아야 되살릴 때 "원래 지출이 없어졌다"고 알린다.
        for refund in refunds:
            _stage_delete(db, refund, caller_id)
        pushes = [(tx, _stage_delete(db, tx, caller_id, keep_snapshot=keep_snapshots)) for tx in deleted]
        db.commit()
    except Exception:
        db.rollback()
        raise
    # growlio가 응답하지 않으면(OFFLINE) 행마다 타임아웃을 기다리지 않게 그 뒤로는 보내지 않고 큐에 맡긴다 — 남은 행은
    # 다음 화면 로드 때 flush_pending이 보낸다. 입금 대기·그 행만의 오류는 다음 행과 무관해 계속 보낸다.
    gave_up = False
    for tx, row in pushes:
        if row is None:
            continue
        if gave_up:
            tx.growlio_sync_failed = bool(bearer_token)
            continue
        gave_up = growlio_push_service.send_staged_for(db, tx, [row], bearer_token, caller_id)
    return BulkDeleteResult(len(deleted), [tx_id for tx_id in unique_ids if tx_id not in found], len(refunds))


def period_or_this_month(date_from: date | None, date_to: date | None, today: date) -> tuple[date, date]:
    """조회 기간 기본값 — 지정하지 않은 쪽은 이번 달 경계로 채운다."""
    default_from, default_to = month_bounds(today)
    return date_from or default_from, date_to or default_to


def list_with_totals(
    db: Session,
    today: date,
    date_from: date | None = None,
    date_to: date | None = None,
    **filters,
) -> dict:
    """가계부 목록(TransactionListOut). 기간 미지정이면 이번 달, 단 검색어(q)가 있으면 기간 제한 없이 전체에서
    찾는다 — 그때 합계도 같은 범위(전체 기간)로 내고, 목록은 최근 `SEARCH_ALL_LIMIT`건까지만(`truncated`).
    `filters`는 `transaction_report_service.list_filter_conditions`의 키워드."""
    if filters.get("q"):
        df, dt = date_from, date_to
    else:
        df, dt = period_or_this_month(date_from, date_to, today)
    limit = SEARCH_ALL_LIMIT if df is None or dt is None else None
    items = list_transactions(db, df, dt, limit=None if limit is None else limit + 1, **filters)
    truncated = limit is not None and len(items) > limit
    totals = transaction_report_service.period_totals(db, df or _ALL_TIME_START, dt or _ALL_TIME_END, **filters)
    return {"items": items[:limit] if truncated else items, "totals": totals, "truncated": truncated}


def list_transactions(
    db: Session,
    date_from: date | None = None,
    date_to: date | None = None,
    *,
    limit: int | None = None,
    **filters,
) -> list[Transaction]:
    """기간 안의 거래, 최근 것부터. `filters`는 `transaction_report_service.list_filter_conditions`의 키워드."""
    query = db.query(Transaction)
    if date_from is not None:
        query = query.filter(Transaction.transaction_date >= date_from)
    if date_to is not None:
        query = query.filter(Transaction.transaction_date <= date_to)
    q = filters.get("q")
    if q and q.strip():
        query = query.join(Category, Transaction.category_id == Category.id)
    query = query.filter(*transaction_report_service.list_filter_conditions(**filters))
    query = query.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
    return (query.limit(limit) if limit is not None else query).all()


_MEMO_SUGGESTION_DAYS = 365
_MEMO_SUGGESTION_SCAN = 500


def memo_suggestions(db: Session, type_: str, query: str, today: date, limit: int = 5) -> list[dict]:
    """메모 칸에 적는 중인 글자가 들어간 예전 메모(최근 1년, 대소문자·앞뒤 공백 무시하고 한 메모로) — 그 글자로 시작하는
    메모 먼저, 그다음 많이 쓴 순, 같으면 최근 순. 카테고리는 그 메모로 가장 최근에 적은 거래의 것. 환불·저축은 뺀다.
    지금 적은 것과 같은 메모는 다시 권하지 않는다."""
    text = query.strip()
    if not text:
        return []
    rows = (
        db.query(Transaction.description, Transaction.category_id)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            Transaction.amount > 0,
            Category.is_savings.is_(False),
            Transaction.savings_product_id.is_(None),
            Transaction.transaction_date >= today - timedelta(days=_MEMO_SUGGESTION_DAYS),
            Transaction.description.ilike(transaction_report_service.contains_pattern(text), escape="\\"),
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(_MEMO_SUGGESTION_SCAN)
    )
    typed = text.casefold()
    groups: dict[str, dict] = {}
    for description, category_id in rows:
        memo = (description or "").strip()
        key = memo.casefold()
        if not memo or key == typed:
            continue
        group = groups.setdefault(key, {"description": memo, "category_id": category_id, "count": 0})
        group["count"] += 1
    # 정렬은 안정적이라 같은 순위면 처음 본 순서(최근 순)가 남는다
    ranked = sorted(groups.values(), key=lambda g: (not g["description"].casefold().startswith(typed), -g["count"]))
    return ranked[:limit]


def frequent_unique_transactions(
    db: Session,
    type_: str,
    today: date,
    is_savings: bool = False,
    limit: int = 8,
    since_days: int = 90,
    scan_limit: int = 300,
) -> list[Transaction]:
    """Transactions grouped by (category, description, amount, account, savings product) within
    the last `since_days` days, ranked by how many times that exact combo was registered (ties
    broken by most recent). Used to let the user one-tap re-register a frequently repeated entry."""
    cutoff = today - timedelta(days=since_days)
    rows = (
        db.query(Transaction)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            Transaction.amount >= 0,  # 환불은 다시 등록할 항목이 아니다
            Category.is_savings.is_(is_savings),
            Transaction.transaction_date >= cutoff,
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(scan_limit)
        .all()
    )
    groups: dict[tuple, dict] = {}
    for tx in rows:
        key = (tx.category_id, tx.description, tx.amount, tx.account_id, tx.savings_product_id, tx.card_id, tx.loan_id)
        group = groups.setdefault(key, {"count": 0, "tx": tx})
        group["count"] += 1
    ranked = sorted(
        groups.values(),
        key=lambda g: (-g["count"], -g["tx"].transaction_date.toordinal(), -g["tx"].id),
    )
    return [g["tx"] for g in ranked[:limit]]
