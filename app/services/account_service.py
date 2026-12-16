import uuid
from datetime import date, datetime
from decimal import Decimal
from types import EllipsisType

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants.account_roles import ACCOUNT_ROLE_LABELS, OWNER_REQUIRED_ROLES
from app.constants.sort_order import DEFAULT_SORT_ORDER
from app.errors import InvalidInputError, NotFoundError
from app.models.account import Account
from app.models.card import Card
from app.models.transaction import Transaction
from app.services import growlio_client, request_cache, user_service
from app.services.growlio_client import GrowlioSyncError
from app.utils.dates import now_kst


@request_cache.memoized
def list_accounts(db: Session, active_only: bool = True) -> list[Account]:
    query = db.query(Account)
    if active_only:
        query = query.filter(Account.is_active.is_(True))
    return query.order_by(Account.sort_order, Account.name).all()


class AccountRoleOwnerRequiredError(InvalidInputError):
    pass


class AccountNotFoundError(NotFoundError):
    """잔액을 맞추려는 계좌가 없거나 비활성이다."""


def _validate_role(role: str | None, owner_user_id: uuid.UUID | None) -> None:
    """월급·용돈 통장은 한 사람의 돈이라 소유자가 있어야 한다. 고정비·생활비 통장은 한 사람 명의를 공동으로
    쓰는 경우가 흔해 소유자가 있어도 막지 않는다."""
    if role in OWNER_REQUIRED_ROLES and owner_user_id is None:
        raise AccountRoleOwnerRequiredError(f"{ACCOUNT_ROLE_LABELS[role]}은 소유자를 지정해야 합니다.")


def create_account(
    db: Session,
    name: str,
    account_type: str,
    initial_balance: Decimal,
    owner_user_id: uuid.UUID | None = None,
    role: str | None = None,
    now: datetime | None = None,
) -> Account:
    user_service.validate_owner(db, owner_user_id)
    _validate_role(role, owner_user_id)
    account = Account(
        name=name,
        account_type=account_type,
        initial_balance=initial_balance,
        sort_order=DEFAULT_SORT_ORDER,
        owner_user_id=owner_user_id,
        role=role,
        balance_checked_at=now or now_kst(),
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def _rebase_initial_balance(account: Account, target_current: Decimal, current: Decimal) -> None:
    """화면상 '현재 잔액'(= initial_balance + 거래 순증감액)이 target_current와 정확히 일치하도록
    initial_balance를 역산해 재설정한다. current는 호출부가 이미 아는 현재 잔액
    (current_balance() 또는 balances_for()의 값)이라 여기서 다시 조회하지 않는다 —
    update_account/sync_account/sync_all_accounts가 공유한다."""
    net_transactions = current - account.initial_balance
    account.initial_balance = target_current - net_transactions


def update_account(
    db: Session,
    account_id: int,
    name: str,
    account_type: str,
    current_balance_value: Decimal | None,
    owner_user_id: uuid.UUID | None = None,
    role: str | None | EllipsisType = ...,
    now: datetime | None = None,
) -> Account | None:
    """`role`을 생략(`...`)하면 기존 용도를 유지한다 — 그래도 바뀐 소유자와 맞는지는 다시 본다. 잔액 확인 시각은 잔액을
    실제로 고쳤을 때만 남긴다(이름만 바꾼 저장은 확인이 아니다)."""
    account = db.get(Account, account_id)
    if account is None:
        return None
    if current_balance_value is None:  # 잔액은 그대로 — 폼을 연 사이 배우자가 적은 거래를 옛 잔액으로 지우지 않게
        current_balance_value = current_balance(db, account)
    user_service.validate_owner(db, owner_user_id, current=account.owner_user_id)
    new_role = account.role if role is ... else role
    _validate_role(new_role, owner_user_id)
    current = current_balance(db, account)
    if current_balance_value != current:
        _rebase_initial_balance(account, current_balance_value, current)
        account.balance_checked_at = now or now_kst()
    account.name = name
    account.account_type = account_type
    account.owner_user_id = owner_user_id
    account.role = new_role
    db.commit()
    db.refresh(account)
    return account


def deactivate_account(db: Session, account_id: int) -> bool:
    """대상이 있으면 비활성화하고 True, 없으면 False (라우터가 404로 변환)."""
    account = db.get(Account, account_id)
    if account is None:
        return False
    account.is_active = False
    account.growlio_account_id = None
    # 비활성 계좌는 잔액·순자산 합산에서 빠진다 — 카드에 남겨 두면 그 카드의 새 거래가 합산되지 않는 계좌로 들어간다.
    # 지난 거래는 실제로 그 계좌에서 나갔으므로 그대로 둔다.
    db.query(Card).filter(Card.payment_account_id == account_id).update({Card.payment_account_id: None})
    db.commit()
    return True


def list_growlio_bank_accounts(bearer_token: str) -> list[dict]:
    """계좌 가져오기 UI를 위해 growlio 계좌 중 은행 계좌(BANK_ACCOUNT)만 전달한다.

    투자성 계좌는 저축상품 가져오기(savings_product_service)의 몫이라 여기서는 제외한다.
    """
    accounts = growlio_client.fetch_account_balances(bearer_token)
    return [a for a in accounts if a["asset_type"] in growlio_client.BANK_ASSET_TYPES]


def import_from_growlio(
    db: Session, growlio_account_ids: list[str], bearer_token: str, owner_user_id: uuid.UUID
) -> list[Account]:
    """선택한 growlio 은행 계좌들을 각각 새 계좌로 1회성 잔액 시딩하며 가져온다.

    이후 잔액은 growlio가 아니라 가계부 거래 내역으로 파생되므로(current_balance) 지속 동기화는 하지 않는다.
    owner_user_id는 가져오기를 실행한 사용자(bearer_token의 주인)로, growlio 자체가 그 사람의
    Supabase JWT 기준으로 스코프된 계좌만 돌려주므로 이 사람이 곧 실제 소유자다.
    """
    if not growlio_account_ids:
        return []
    accounts_by_id = {
        a["id"]: a
        for a in growlio_client.fetch_account_balances(bearer_token)
        if a["asset_type"] in growlio_client.BANK_ASSET_TYPES
    }
    already_linked = growlio_client.already_linked_growlio_ids(db, Account)
    created: list[Account] = []
    for account_id in growlio_account_ids:
        if account_id in already_linked:
            continue
        account = accounts_by_id.get(account_id)
        if account is None:
            continue
        new_account = Account(
            name=account["name"],
            account_type="bank",
            initial_balance=growlio_client.to_decimal_krw(account["current_value_krw"]),
            growlio_account_id=account_id,
            sort_order=DEFAULT_SORT_ORDER,
            owner_user_id=owner_user_id,
        )
        db.add(new_account)
        already_linked.add(account_id)  # 같은 id가 요청에 두 번 와도 한 번만 만든다
        created.append(new_account)
    growlio_client.commit_growlio_links(db)
    for account in created:
        db.refresh(account)
    return created


def sync_account(db: Session, account_id: int, bearer_token: str, *, now: datetime) -> Account | None:
    """연동된 growlio 계좌의 최신 잔액에 맞춰 initial_balance를 역산해 재조정한다.

    계좌 잔액은 거래 내역으로 파생되므로(current_balance) growlio 값을 그대로 덮어쓰지 않고,
    update_account의 "현재 잔액 직접 입력" 역산 로직과 동일하게 이미 반영된 거래 순증감액만큼
    initial_balance를 계산해 화면상 잔액이 growlio 값과 정확히 일치하도록 만든다.
    """
    account = db.get(Account, account_id)
    if account is None:
        return None
    if not account.growlio_account_id:
        raise GrowlioSyncError("연동된 growlio 계좌가 없습니다.")
    accounts = growlio_client.fetch_account_balances(bearer_token)
    match = growlio_client.find_by_growlio_id(accounts, account.growlio_account_id)
    if match is None:
        raise GrowlioSyncError("growlio에서 연동된 계좌를 찾을 수 없습니다. 계좌가 삭제되었을 수 있습니다.")
    _rebase_initial_balance(
        account, growlio_client.to_decimal_krw(match["current_value_krw"]), current_balance(db, account)
    )
    account.last_synced_at = now
    db.commit()
    db.refresh(account)
    return account


def sync_all_accounts(db: Session, bearer_token: str, *, now: datetime) -> tuple[int, list[dict]]:
    """연동된 계좌를 모두 한 번에 동기화한다 (자산현황 "전체 동기화").

    growlio 목록은 1회만 조회해 여러 계좌에 매칭한다 - 건별 sync_account처럼 계좌마다
    growlio를 재호출하지 않는다. 배우자 소유 등으로 매칭이 안 되는 계좌는 예외를 던지지
    않고 failed 목록에 담아 나머지 계좌 동기화를 계속 진행한다.
    """
    linked_accounts = [a for a in list_accounts(db) if a.growlio_account_id]
    if not linked_accounts:
        return 0, []
    growlio_accounts = growlio_client.fetch_account_balances(bearer_token)
    balances = balances_for(db, [a.id for a in linked_accounts])  # 계좌마다 current_balance()를 재조회하지 않도록 배치
    synced_count, failed = growlio_client.sync_linked_rows(
        linked_accounts,
        growlio_accounts,
        now=now,
        apply=lambda account, match: _rebase_initial_balance(
            account, growlio_client.to_decimal_krw(match["current_value_krw"]), balances[account.id]
        ),
    )
    db.commit()
    return synced_count, failed


def current_balance(db: Session, account: Account) -> Decimal:
    rows = (
        db.query(Transaction.type, func.sum(Transaction.amount))
        .filter(Transaction.account_id == account.id)
        .group_by(Transaction.type)
        .all()
    )
    return _balance(account, {tx_type: amount or Decimal("0") for tx_type, amount in rows})


def _balance(account: Account, totals_by_type: dict[str, Decimal]) -> Decimal:
    """현재 잔액 = 초기잔액 + 입금(income) - 출금(expense)."""
    return (
        Decimal(account.initial_balance)
        + totals_by_type.get("income", Decimal("0"))
        - totals_by_type.get("expense", Decimal("0"))
    )


def balances_for(db: Session, account_ids: list[int]) -> dict[int, Decimal]:
    """account_id별 현재 잔액(초기잔액 + 입금 - 출금)을 한 번의 쿼리로 계산한다 — 계좌 개수만큼
    current_balance()를 반복 호출하는 N+1을 피하기 위한 배치 버전."""
    if not account_ids:
        return {}
    return _balances_of(db, db.query(Account).filter(Account.id.in_(account_ids)).all())


def balances_on(db: Session, accounts: list[Account], today: date) -> dict[int, Decimal]:
    """오늘까지의 거래만 본 잔액 — 은행 앱에 보이는 값과 견줄 때. `balances_for`는 미래 날짜로 미리 적은 거래도 센다."""
    return _balances_of(db, accounts, until=today)


def _balances_of(db: Session, accounts: list[Account], until: date | None = None) -> dict[int, Decimal]:
    if not accounts:
        return {}
    account_ids = [account.id for account in accounts]
    query = db.query(Transaction.account_id, Transaction.type, func.sum(Transaction.amount)).filter(
        Transaction.account_id.in_(account_ids)
    )
    if until is not None:
        query = query.filter(Transaction.transaction_date <= until)
    rows = query.group_by(Transaction.account_id, Transaction.type).all()
    totals: dict[int, dict[str, Decimal]] = {}
    for account_id, tx_type, amount in rows:
        totals.setdefault(account_id, {})[tx_type] = amount or Decimal("0")

    return {account.id: _balance(account, totals.get(account.id, {})) for account in accounts}


def list_with_balances(db: Session) -> list[dict]:
    accounts = list_accounts(db)
    balances = _balances_of(db, accounts)
    return [{"account": account, "balance": balances[account.id]} for account in accounts]


def list_balance_checks(db: Session, today: date) -> list[dict]:
    """"잔액 맞추기" 화면 — 활성 계좌의 오늘 잔액과 실제 잔액을 마지막으로 맞춘 시각(직접 적음·growlio 동기화 중 최근)."""
    accounts = list_accounts(db)
    balances = balances_on(db, accounts, today)
    return [
        {
            "account_id": a.id,
            "account_name": a.name,
            "balance": balances[a.id],
            "checked_at": max((t for t in (a.balance_checked_at, a.last_synced_at) if t is not None), default=None),
        }
        for a in accounts
    ]


def reconcile_balances(db: Session, actual_by_id: dict[int, Decimal], *, now: datetime) -> None:
    """여러 계좌의 잔액을 **오늘** 실제 잔액에 한꺼번에 맞춘다. 미래 날짜로 적은 거래는 그 위에 그대로 더해진다(그 거래까지 든
    화면 잔액에 맞추면 그만큼 어긋난다). 하나라도 없거나 비활성이면 아무것도 바꾸지 않는다."""
    accounts = db.query(Account).filter(Account.id.in_(actual_by_id), Account.is_active.is_(True)).all()
    if len(accounts) != len(actual_by_id):
        raise AccountNotFoundError("계좌를 찾을 수 없습니다. 화면을 새로 고친 뒤 다시 시도해 주세요.")
    balances = balances_on(db, accounts, now.date())
    for account in accounts:
        _rebase_initial_balance(account, actual_by_id[account.id], balances[account.id])
        account.balance_checked_at = now
    db.commit()
