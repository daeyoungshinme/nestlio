"""지출 묶음(결혼 준비 등) — CRUD, 항목별·사람별 합계, 거래 일괄 묶기.

합계와 목록은 가계부와 같은 기준으로 저축 거래를 뺀다(`is_savings_transaction`). 거래 ↔ 항목 연결 규칙은
`transaction_validation`에 있다(거래 저장·되돌리기와 공유)."""

from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy import case, func, not_, select
from sqlalchemy.orm import Session, selectinload

from app.constants.currencies import FOREIGN_CURRENCIES
from app.errors import ConflictError, InvalidInputError
from app.models.expense_project import ExpenseProject, ExpenseProjectItem
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.expense_project import ExpenseProjectItemIn
from app.services import transaction_refund_service
from app.services.transaction_report_service import is_savings_transaction
from app.services.transaction_validation import lock_with_refunds, validate_project_item


class ExpenseProjectInUseError(ConflictError):
    pass


class InvalidExpenseProjectItemsError(InvalidInputError):
    pass


class AssignTransactionNotFoundError(InvalidInputError):
    pass


def _usage(db: Session, item_ids: Sequence[int]) -> dict[int, tuple[Decimal, int]]:
    """항목 id → (사용액, 건수). 거래가 없는 항목은 키가 없다 — 환불만 묶인 항목도 키가 있다(삭제 가드 `_release_items`와
    화면의 `has_transactions`가 이걸로 본다). 사용액은 환불을 뺀 순액이고, 건수는 지출만 센다(환불은 따로 한 건이 아니다)."""
    if not item_ids:
        return {}
    rows = (
        db.query(
            Transaction.expense_project_item_id,
            func.sum(Transaction.amount),
            func.count(case((Transaction.amount > 0, Transaction.id))),
        )
        .filter(Transaction.expense_project_item_id.in_(item_ids), not_(is_savings_transaction()))
        .group_by(Transaction.expense_project_item_id)
        .all()
    )
    return {item_id: (amount or Decimal("0"), count) for item_id, amount, count in rows}


def _to_out(project: ExpenseProject, usage: dict[int, tuple[Decimal, int]]) -> dict:
    items = []
    for item in project.items:
        spent, count = usage.get(item.id, (Decimal("0"), 0))
        items.append(
            {
                "id": item.id,
                "name": item.name,
                "budget_amount": item.budget_amount,
                "spent": spent,
                "transaction_count": count,
                "has_transactions": item.id in usage,
            }
        )
    return {
        "id": project.id,
        "name": project.name,
        "is_active": project.is_active,
        "total_budget": sum((i["budget_amount"] for i in items), Decimal("0")),
        "total_spent": sum((i["spent"] for i in items), Decimal("0")),
        "transaction_count": sum(i["transaction_count"] for i in items),
        "has_transactions": any(i["has_transactions"] for i in items),
        "items": items,
    }


def _single_out(db: Session, project: ExpenseProject) -> dict:
    return _to_out(project, _usage(db, [item.id for item in project.items]))


def list_projects(db: Session) -> list[dict]:
    """보관한 묶음까지 전부 — 진행 중 먼저, 최근에 만든 순."""
    projects = (
        db.query(ExpenseProject)
        .options(selectinload(ExpenseProject.items))
        .order_by(ExpenseProject.is_active.desc(), ExpenseProject.id.desc())
        .all()
    )
    usage = _usage(db, [item.id for project in projects for item in project.items])
    return [_to_out(project, usage) for project in projects]


def _owner_totals(db: Session, transactions: list[Transaction]) -> list[dict]:
    """쓴 사람(owner)별 합계 — 공통은 맨 뒤. 제거된 배우자의 지난 지출도 이름으로 보이게 전체 사용자에서 찾는다."""
    totals: dict = {}
    for tx in transactions:
        totals[tx.owner_user_id] = totals.get(tx.owner_user_id, Decimal("0")) + tx.amount
    names = {user.id: user.display_name for user in db.query(User).all()}
    rows = [
        {
            "owner_user_id": owner_id,
            "display_name": "공통" if owner_id is None else names.get(owner_id, "알 수 없음"),
            "amount": amount,
        }
        for owner_id, amount in totals.items()
    ]
    return sorted(rows, key=lambda r: (r["owner_user_id"] is None, r["display_name"]))


def _foreign_totals(transactions: list[Transaction]) -> list[dict]:
    """외화로 낸 지출의 통화별 합 — 여행 묶음의 "¥42,000 · $120". 통화 목록 순(`FOREIGN_CURRENCIES`)이고, 원화 합과 달리
    외화 칸이 있는 거래만 더한다(환불은 외화를 싣지 않는다)."""
    totals: dict[str, Decimal] = {}
    for tx in transactions:
        if tx.foreign_currency is not None and tx.foreign_amount is not None:
            totals[tx.foreign_currency] = totals.get(tx.foreign_currency, Decimal("0")) + tx.foreign_amount
    order = {code: i for i, code in enumerate(FOREIGN_CURRENCIES)}
    return [
        {"currency": code, "amount": amount}
        for code, amount in sorted(totals.items(), key=lambda kv: order.get(kv[0], len(order)))
    ]


def detail(db: Session, project_id: int) -> dict | None:
    project = db.get(ExpenseProject, project_id)
    if project is None:
        return None
    transactions = (
        db.query(Transaction)
        .filter(
            Transaction.expense_project_item_id.in_([item.id for item in project.items]),
            not_(is_savings_transaction()),
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .all()
    )
    return {
        **_single_out(db, project),
        "owners": _owner_totals(db, transactions),
        "foreign_totals": _foreign_totals(transactions),
        "transactions": transactions,
    }


def _lock(db: Session, project_id: int) -> ExpenseProject | None:
    """묶음과 그 항목을 잠그고 다시 읽는다 — 두 사람이 동시에 항목을 고치거나, 지우는 사이 거래가 연결되지 않게
    (거래의 FK 저장은 항목 행의 KEY SHARE 잠금을 기다린다). `ExpenseProjectItem.project`가 joined라 id만 고른다."""
    if db.execute(select(ExpenseProject.id).where(ExpenseProject.id == project_id).with_for_update()).first() is None:
        return None
    db.execute(select(ExpenseProjectItem.id).where(ExpenseProjectItem.project_id == project_id).with_for_update())
    return db.get(ExpenseProject, project_id, populate_existing=True)


def _release_items(db: Session, items: list[ExpenseProjectItem]) -> None:
    """지울 항목에 거래가 있으면 409. 화면에 보이지 않는 저축 거래(나중에 저축으로 바뀐 카테고리)는 연결만 푼다 —
    남기면 목록에 없는 거래 때문에 항목을 영영 못 지운다."""
    item_ids = [item.id for item in items]
    if not item_ids:
        return
    usage = _usage(db, item_ids)
    in_use = [item.name for item in items if item.id in usage]
    if in_use:
        raise ExpenseProjectInUseError(
            f"거래가 묶여 있어 지울 수 없습니다: {', '.join(in_use)}. 거래를 다른 항목으로 옮기거나 풀어 주세요."
        )
    db.query(Transaction).filter(Transaction.expense_project_item_id.in_(item_ids)).update(
        {Transaction.expense_project_item_id: None}, synchronize_session="fetch"
    )


def create_project(db: Session, name: str, items: list[ExpenseProjectItemIn]) -> dict:
    if any(item.id is not None for item in items):
        raise InvalidExpenseProjectItemsError("새 묶음에는 새 항목만 넣을 수 있습니다.")
    project = ExpenseProject(
        name=name,
        items=[
            ExpenseProjectItem(name=item.name, budget_amount=item.budget_amount, sort_order=order)
            for order, item in enumerate(items)
        ],
    )
    db.add(project)
    db.commit()
    return _single_out(db, project)


def update_project(db: Session, project_id: int, name: str, items: list[ExpenseProjectItemIn]) -> dict | None:
    """이름과 항목 목록을 통째로 맞춘다 — id가 있는 항목은 고치고, 없는 것은 만들고, 빠진 것은 지운다(거래가 있으면 409)."""
    project = _lock(db, project_id)
    if project is None:
        return None
    current = {item.id: item for item in project.items}
    kept_ids = {item.id for item in items if item.id is not None}
    if not kept_ids <= current.keys():
        raise InvalidExpenseProjectItemsError("묶음 항목을 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")
    _release_items(db, [item for item_id, item in current.items() if item_id not in kept_ids])
    project.name = name
    updated = []
    for order, payload in enumerate(items):
        item = current[payload.id] if payload.id is not None else ExpenseProjectItem()
        item.name, item.budget_amount, item.sort_order = payload.name, payload.budget_amount, order
        updated.append(item)
    project.items = updated
    db.commit()
    return _single_out(db, project)


def set_active(db: Session, project_id: int, is_active: bool) -> dict | None:
    """보관(False)·보관 해제(True). 보관해도 묶인 거래와 합계는 그대로 남는다."""
    project = db.get(ExpenseProject, project_id)
    if project is None:
        return None
    project.is_active = is_active
    db.commit()
    return _single_out(db, project)


def delete_project(db: Session, project_id: int) -> bool:
    project = _lock(db, project_id)
    if project is None:
        return False
    _release_items(db, list(project.items))
    db.delete(project)
    db.commit()
    return True


def assign_transactions(db: Session, transaction_ids: list[int], item_id: int | None) -> int:
    """거래 여러 건을 항목에 묶는다(이미 묶인 거래는 옮긴다, `item_id=None`이면 푼다). 하나라도 없거나 묶을 수 없으면
    아무것도 바꾸지 않는다. 원 거래를 옮기면 같은 항목이던 연결된 환불도 따라간다(거래 수정과 같은 규칙) — 그래서
    연결된 환불만 원 거래와 다른 항목으로 옮기는 것은 409."""
    unique_ids = list(dict.fromkeys(transaction_ids))
    lock_with_refunds(db, unique_ids)
    transactions = db.query(Transaction).filter(Transaction.id.in_(unique_ids)).populate_existing().all()
    if len(transactions) != len(unique_ids):
        raise AssignTransactionNotFoundError("거래 중 일부를 찾을 수 없습니다. 새로고침한 뒤 다시 시도해 주세요.")
    moving = {tx.id for tx in transactions}
    for tx in transactions:
        validate_project_item(db, tx.category_id, tx.type, item_id, new_item=item_id != tx.expense_project_item_id)
        if tx.refund_of_id is not None and tx.refund_of_id not in moving:
            original = db.get(Transaction, tx.refund_of_id)
            transaction_refund_service.ensure_follows_original(tx, original, {"expense_project_item_id": item_id})
    for tx in transactions:
        transaction_refund_service.follow_original(
            db, tx.id, "expense_project_item_id", tx.expense_project_item_id, item_id
        )
    for tx in transactions:
        tx.expense_project_item_id = item_id
    db.commit()
    return len(transactions)
