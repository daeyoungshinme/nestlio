"""부부 통장 구성 — 추천 구성(각자 월급·용돈 통장 + 공동 고정비·생활비 통장)에 맞춰 계좌 용도(`Account.role`)를
점검하고(`slots`), 그 달 계획으로 "누가 어느 통장에 얼마를 보낼지" 배분표를 만든다(`members`).

공동 몫 = 고정비 계획 + 변동·비정기 계획 + 저축·투자 계획에서 소유자 없는 수입(공동 수입)을 뺀 금액. 이를 각자 수입
비율로 나눈다. 수입 비율의 근거는 그 달 수입 계획(사람별 `owner_user_id`) → 없으면 직전 3개월 사람별 실제 수입 평균 →
그것도 없으면 똑같이. 용돈은 계획과 별개로 각자 수입에서 빼는 돈으로 본다(계획에 용돈 항목이 있으면 이중으로 잡힌다 —
`notes`로 안내만). 계좌 간 이체 거래는 기록하지 않으므로 안내 전용이며 DB에 쓰지 않는다. 계산(`compute`)은 순수 함수다."""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants.account_roles import ACCOUNT_ROLE_LABELS
from app.models.account import Account
from app.models.card import Card
from app.models.transaction import Transaction
from app.services import (
    allowance_service,
    cashflow_plan_service,
    coaching_settings_service,
    request_cache,
    savings_coaching_service,
    savings_product_plan_service,
    transaction_report_service,
    user_service,
)
from app.utils.dates import parse_year_month, recent_month_starts, span_bounds
from app.utils.money import whole_won

_ZERO = Decimal("0")
RECENT_MONTHS = 3
IncomeBasis = Literal["plan", "recent_average", "equal"]
SlotStatus = Literal["ok", "missing", "optional", "duplicate"]
# 계획 항목 이름·카테고리에 이 말이 있으면 용돈이 계획에도 들어 있다고 보고 이중 계산을 안내한다.
ALLOWANCE_KEYWORD = "용돈"


@dataclass(frozen=True)
class Member:
    user_id: uuid.UUID
    display_name: str
    income: Decimal
    allowance: Decimal


@dataclass(frozen=True)
class MemberShare:
    user_id: uuid.UUID
    display_name: str
    income: Decimal
    ratio_pct: float
    fixed: Decimal  # 공동 고정비 통장으로
    living: Decimal  # 공동 생활비 통장으로
    savings: Decimal  # 저축·투자로
    allowance: Decimal  # 내 용돈 통장으로
    remaining: Decimal  # 음수면 부족액

    @property
    def shared_total(self) -> Decimal:
        return self.fixed + self.living + self.savings


@dataclass(frozen=True)
class Distribution:
    basis: IncomeBasis
    fixed: Decimal  # 공동 수입을 뺀 뒤 두 사람이 채울 몫
    living: Decimal
    savings: Decimal
    shared_income: Decimal
    members: list[MemberShare] = field(default_factory=list)


def _split(amount: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """원 단위로 나누고 반올림 차액은 가장 큰 몫(동률이면 앞)에 붙여 합계가 정확히 `amount`가 되게 한다."""
    total = sum(weights, _ZERO)
    if not weights:
        return []
    if total <= 0:
        weights = [Decimal("1")] * len(weights)
        total = Decimal(len(weights))
    parts = [whole_won(amount * w / total) for w in weights]
    biggest = max(range(len(weights)), key=lambda i: (weights[i], -i))
    parts[biggest] += amount - sum(parts, _ZERO)
    return parts


def compute(
    *,
    members: list[Member],
    basis: IncomeBasis,
    shared_income: Decimal,
    fixed: Decimal,
    living: Decimal,
    savings: Decimal,
) -> Distribution:
    """공동 수입은 세 몫(고정비·생활비·저축)에 비례해 먼저 채우고, 남은 몫을 각자 수입 비율로 나눈다."""
    pools = {"fixed": fixed, "living": living, "savings": savings}
    pool_total = sum(pools.values(), _ZERO)
    need = whole_won(max(pool_total - shared_income, _ZERO))
    # 공동 수입이 채우고 남은 몫을 원래 비율대로 세 통장에 나눈다(합계 = need).
    names = list(pools)
    if pool_total > 0:
        remaining_pools = dict(zip(names, _split(need, [pools[n] for n in names]), strict=True))
    else:
        remaining_pools = dict.fromkeys(names, _ZERO)

    weights = [m.income if basis != "equal" else Decimal("1") for m in members]
    total_weight = sum(weights, _ZERO)
    shares = {n: _split(remaining_pools[n], weights) for n in names}
    rows = []
    for i, m in enumerate(members):
        ratio = float(weights[i] / total_weight * 100) if total_weight > 0 else 0.0
        fixed_i, living_i, savings_i = shares["fixed"][i], shares["living"][i], shares["savings"][i]
        rows.append(
            MemberShare(
                user_id=m.user_id,
                display_name=m.display_name,
                income=m.income,
                ratio_pct=round(ratio, 1),
                fixed=fixed_i,
                living=living_i,
                savings=savings_i,
                allowance=m.allowance,
                remaining=m.income - fixed_i - living_i - savings_i - m.allowance,
            )
        )
    return Distribution(
        basis=basis,
        fixed=remaining_pools["fixed"],
        living=remaining_pools["living"],
        savings=remaining_pools["savings"],
        shared_income=shared_income,
        members=rows,
    )


def _recent_income_by_owner(db: Session, month_start: date) -> dict[uuid.UUID | None, Decimal]:
    """직전 3개월(그 달 제외) 사람별 실제 수입의 월평균. 소유자 없는 수입은 None 키."""
    start, end = span_bounds(recent_month_starts(month_start, RECENT_MONTHS, include_anchor=False))
    rows = (
        db.query(Transaction.owner_user_id, func.sum(Transaction.amount))
        .filter(Transaction.type == "income", *transaction_report_service.period_expense_filters(start, end))
        .group_by(Transaction.owner_user_id)
        .all()
    )
    return {owner: whole_won((amount or _ZERO) / RECENT_MONTHS) for owner, amount in rows}


def _income_basis(
    plan_income: dict[uuid.UUID | None, Decimal], recent_income: dict[uuid.UUID | None, Decimal], user_ids: list
) -> tuple[IncomeBasis, dict[uuid.UUID | None, Decimal]]:
    if any(plan_income.get(uid, _ZERO) > 0 for uid in user_ids):
        return "plan", plan_income
    if any(recent_income.get(uid, _ZERO) > 0 for uid in user_ids):
        return "recent_average", recent_income
    return "equal", plan_income


def _slot(role: str, owner: uuid.UUID | None, owner_name: str | None, accounts: list[Account], optional: bool) -> dict:
    if not accounts:
        status: SlotStatus = "optional" if optional else "missing"
    elif len(accounts) > 1 and role != "salary":  # 월급통장은 여럿이어도 된다(급여·부수입 따로)
        status = "duplicate"
    else:
        status = "ok"
    return {
        "role": role,
        "label": ACCOUNT_ROLE_LABELS[role],
        "owner_user_id": owner,
        "owner_name": owner_name,
        "accounts": [{"id": a.id, "name": a.name} for a in accounts],
        "status": status,
        "hint": None,
    }


def _slots(db: Session, members: list[Member]) -> list[dict]:
    accounts = db.query(Account).filter(Account.is_active.is_(True)).order_by(Account.sort_order, Account.name).all()
    by_role: dict[str, list[Account]] = defaultdict(list)
    for account in accounts:
        if account.role:
            by_role[account.role].append(account)
    slots = []
    for m in members:
        for role in ("salary", "allowance"):
            owned = [a for a in by_role[role] if a.owner_user_id == m.user_id]
            slots.append(_slot(role, m.user_id, m.display_name, owned, optional=role == "allowance" and m.allowance <= 0))
    for role in ("fixed", "living"):
        slots.append(_slot(role, None, None, by_role[role], optional=False))
    living = next(s for s in slots if s["role"] == "living")
    living_ids = [a["id"] for a in living["accounts"]]
    if living_ids:
        has_card = (
            db.query(Card.id)
            .filter(Card.is_active.is_(True), Card.payment_account_id.in_(living_ids))
            .first()
            is not None
        )
        if not has_card:
            living["hint"] = "장보기·외식에 쓰는 카드의 결제계좌를 생활비 통장으로 지정하면 생활비 지출이 이 통장에서 빠집니다."
    return slots


def _allowance_in_plan(items: list[cashflow_plan_service.MonthPlanItem]) -> bool:
    return any(
        item.section in ("variable", "irregular")
        and (ALLOWANCE_KEYWORD in item.name or ALLOWANCE_KEYWORD in (item.category_name or ""))
        for item in items
    )


def _emergency_fund(
    db: Session, month_start: date, fund_context: tuple[Decimal | None, Decimal | None] | None
) -> dict | None:
    """비상금이 목표 개월(설정)에 못 미치면 부족액 — 남는 돈에서 먼저 채우길 권한다. 비상금 상품이 없거나 평균 고정지출을
    모르면 None."""
    balance, avg_fixed = (
        fund_context if fund_context is not None else savings_coaching_service.emergency_fund_context(db, month_start)
    )
    if balance is None or not avg_fixed or avg_fixed <= 0:
        return None
    target_months = coaching_settings_service.get_thresholds(db)["emergency_fund_target_months"]
    target = whole_won(avg_fixed * target_months)
    return {
        "balance": balance,
        "target": target,
        "target_months": target_months,
        "shortfall": max(target - balance, _ZERO),
    }


@request_cache.scoped
def build(
    db: Session, year_month: str, *, fund_context: tuple[Decimal | None, Decimal | None] | None = None
) -> dict:
    """`fund_context`는 호출부가 같은 달의 `emergency_fund_context`를 이미 조회했으면 넘겨 재조회를 피한다(코칭)."""
    month_start = parse_year_month(year_month)
    users = user_service.list_users(db)
    # 그 달 용돈(달별 기록) — 지난 달 배분표가 지금 금액으로 바뀌지 않게
    allowances = allowance_service.allowances_for_month(db, year_month, users)
    items = cashflow_plan_service.list_items(db, year_month)

    plan_income: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: _ZERO)
    for item in items:
        if item.section == "income":
            plan_income[item.owner_user_id] += item.amount
    user_ids = [u.id for u in users]
    basis, income_source = _income_basis(plan_income, _recent_income_by_owner(db, month_start), user_ids)
    members = [
        Member(u.id, u.display_name, income_source.get(u.id, _ZERO), allowances.get(u.id, _ZERO))
        for u in sorted(users, key=lambda u: u.display_name)
    ]
    # 현재 구성원이 아닌(제거된 배우자) 소유의 수입 계획은 공동 수입으로 본다 — 그 돈도 가구에 들어온다.
    shared_income = sum((amount for owner, amount in income_source.items() if owner not in user_ids), _ZERO)

    summary = cashflow_plan_service.compute_summary(items)
    savings_plan, _ = savings_product_plan_service.plan_totals_for_month(db, year_month)
    dist = compute(
        members=members,
        basis=basis,
        shared_income=shared_income,
        fixed=summary["fixed"]["planned"],
        living=summary["variable"]["planned"] + summary["irregular"]["planned"],
        savings=savings_plan,
    )

    notes = []
    if _allowance_in_plan(items):
        notes.append("계획의 변동·비정기 지출에 '용돈' 항목이 있어요. 용돈은 각자 수입에서 따로 빼므로 두 번 잡힐 수 있어요.")
    if dist.fixed + dist.living + dist.savings == 0 and dist.shared_income == 0:
        notes.append("이번 달 계획이 비어 있어 공동 몫을 계산할 수 없어요. 계획에서 고정비·생활비·저축을 먼저 정해 주세요.")

    return {
        "year_month": year_month,
        "basis": dist.basis,
        "shared": {
            "fixed": dist.fixed,
            "living": dist.living,
            "savings": dist.savings,
            "shared_income": dist.shared_income,
        },
        "members": [{**vars(m), "shared_total": m.shared_total} for m in dist.members],
        "slots": _slots(db, members),
        "emergency_fund": _emergency_fund(db, month_start, fund_context),
        "notes": notes,
    }
