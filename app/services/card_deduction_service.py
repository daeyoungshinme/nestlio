"""연말정산 신용카드 등 소득공제 점검 — 올해 카드 사용액이 총급여 25% 문턱과 한도의 어디쯤인지 추정한다.

공제는 쓴 사람이 아니라 **카드 명의자** 기준이라 `Card.owner_user_id`로 나눈다. 등록 카드가 없는 거래만 거래의
owner_user_id를 쓴다. 명의를 알 수 없으면(명의자 없는 카드, 카드 없는 공통 지출) "명의 미지정"으로 따로 보여준다.
현금·계좌이체는 현금영수증을 받았는지 알 수 없어 예상액에 넣지 않고 금액만 보여준다.

총급여·자녀 수는 용돈(allowance_service)처럼 가구 공유 설정에 사람별 키로 둔다. 계산(`estimate`)은 순수 함수다."""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.constants.card_deduction import (
    CARD_DEDUCTION_RULES,
    EXCLUDED_BENCHMARK_GROUPS,
    EXCLUDED_NAME_KEYWORDS,
    MAX_CHILDREN,
    CardDeductionRule,
)
from app.errors import InvalidInputError
from app.models.card import Card
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.user import User
from app.services import spending_review_service, transaction_report_service, user_service, user_setting_service
from app.utils.dates import year_bounds
from app.utils.money import whole_won

SALARY_PREFIX = "card_deduction_salary:"
CHILDREN_PREFIX = "card_deduction_children:"

_ZERO = Decimal("0")


class CardDeductionUserNotFoundError(InvalidInputError):
    pass


@dataclass(frozen=True)
class Estimate:
    threshold: Decimal
    remaining_to_threshold: Decimal
    limit: Decimal
    deduction: Decimal
    # credit: 신용카드 누계가 문턱보다 작아 신용카드로 써도 공제액이 줄지 않는다 / debit: 이제 체크카드가 유리 / any: 한도를 채움
    next_method: Literal["credit", "debit", "any"]
    credit_room: Decimal


def estimate(rule: CardDeductionRule, salary: Decimal, children: int, credit: Decimal, debit: Decimal) -> Estimate:
    """문턱(총급여 25%)은 공제율이 낮은 신용카드 사용분부터 채운다(법 제126조의2 ②). 그래서 신용카드 누계가 문턱보다
    작은 동안은 신용카드로 더 써도 체크카드와 공제액이 같다."""
    # 지난해 쓴 것을 올해 환불하면 누계가 음수일 수 있다.
    credit, debit = max(credit, _ZERO), max(debit, _ZERO)
    threshold = whole_won(salary * rule.threshold_rate)
    credit_in_threshold = min(credit, threshold)
    debit_in_threshold = min(debit, threshold - credit_in_threshold)
    raw = (credit - credit_in_threshold) * rule.credit_rate + (debit - debit_in_threshold) * rule.debit_rate
    limits = rule.limits_low if salary <= rule.salary_boundary else rule.limits_high
    limit = limits[min(children, len(limits) - 1)]
    credit_room = max(threshold - credit, _ZERO)
    return Estimate(
        threshold=threshold,
        remaining_to_threshold=max(threshold - credit - debit, _ZERO),
        limit=limit,
        deduction=whole_won(min(raw, limit)),
        next_method="any" if raw >= limit else "credit" if credit_room > 0 else "debit",
        credit_room=credit_room,
    )


def is_excluded_category(name: str, benchmark_group: str | None, is_debt: bool) -> bool:
    """카드로 내도 공제에서 빠질 것으로 추정하는 카테고리 — 대출 상환·보험·주거(월세·관리비)·통신·세금/공과금."""
    return (
        is_debt
        or benchmark_group in EXCLUDED_BENCHMARK_GROUPS
        or spending_review_service.is_insurance_category(name, benchmark_group)
        or spending_review_service.is_housing_category(name, benchmark_group)
        or any(keyword in name for keyword in EXCLUDED_NAME_KEYWORDS)
    )


@dataclass
class Usage:
    credit: Decimal = _ZERO
    debit: Decimal = _ZERO
    cash: Decimal = _ZERO  # 현금·계좌이체 등 — 현금영수증을 받은 것만 공제돼 예상액에 넣지 않는다
    excluded: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: _ZERO))

    def as_dict(self) -> dict:
        """화면용 — 지난해 쓴 것을 올해 환불하면 누계가 음수일 수 있어 0에서 자른다(`estimate`와 같은 기준)."""
        excluded = {name: amount for name, amount in self.excluded.items() if amount > 0}
        ranked = sorted(excluded.items(), key=lambda kv: (-kv[1], kv[0]))
        return {
            "credit": max(self.credit, _ZERO),
            "debit": max(self.debit, _ZERO),
            "cash": max(self.cash, _ZERO),
            "excluded_total": sum(excluded.values(), _ZERO),
            "excluded": [{"category_name": name, "amount": amount} for name, amount in ranked],
        }


def _usage_by_holder(db: Session, start: date, end: date) -> dict[uuid.UUID | None, Usage]:
    holder = case((Transaction.card_id.isnot(None), Card.owner_user_id), else_=Transaction.owner_user_id)
    rows = (
        db.query(
            holder,
            Transaction.payment_method,
            Category.name,
            Category.benchmark_group,
            Category.is_debt,
            func.sum(Transaction.amount),
        )
        .select_from(Transaction)
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(Card, Transaction.card_id == Card.id)
        .filter(*transaction_report_service.period_expense_filters(start, end), Transaction.type == "expense")
        .group_by(holder, Transaction.payment_method, Category.name, Category.benchmark_group, Category.is_debt)
        .all()
    )
    usage: dict[uuid.UUID | None, Usage] = defaultdict(Usage)
    for holder_id, method, name, benchmark_group, is_debt, amount in rows:
        person = usage[holder_id]
        if is_excluded_category(name, benchmark_group, is_debt):
            # 카드로 낸 것만 — 계좌이체한 월세까지 "제외했다"고 보여주면 카드 누계와 대조가 안 된다.
            if method in ("credit_card", "debit_card"):
                person.excluded[name] += amount
        elif method == "credit_card":
            person.credit += amount
        elif method == "debit_card":
            person.debit += amount
        else:
            person.cash += amount
    return usage


def _parse_salary(raw: str) -> Decimal:
    amount = Decimal(raw)
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"invalid salary {raw!r}")
    return amount


def _parse_children(raw: str) -> int:
    count = int(raw)
    if not 0 <= count <= MAX_CHILDREN:
        raise ValueError(f"invalid children count {raw!r}")
    return count


def list_profiles(db: Session, users: list[User] | None = None) -> list[dict]:
    """현재 구성원마다 {user_id, display_name, salary, children}, 이름순. 미설정·손상된 값은 0."""
    if users is None:
        users = user_service.list_users(db)
    ids = [str(u.id) for u in users]
    salaries = user_setting_service.get_overrides(db, SALARY_PREFIX, ids, parse=_parse_salary, default=lambda _f: _ZERO)
    children = user_setting_service.get_overrides(db, CHILDREN_PREFIX, ids, parse=_parse_children, default=lambda _f: 0)
    return [
        {
            "user_id": u.id,
            "display_name": u.display_name,
            "salary": salaries[str(u.id)],
            "children": children[str(u.id)],
        }
        for u in users
    ]


def set_profiles(db: Session, items: list[tuple[uuid.UUID, Decimal, int]], updated_by: uuid.UUID) -> list[dict]:
    """사람별 총급여·자녀 수 저장. 가구 구성원이 아니면 400 — 한 번의 커밋으로 다 저장하거나 하나도 안 한다."""
    values: dict[str, str] = {}
    for user_id, salary, children in items:
        if user_service.get_active_user(db, user_id) is None:
            raise CardDeductionUserNotFoundError("가구 구성원을 찾을 수 없습니다.")
        values[f"{SALARY_PREFIX}{user_id}"] = str(salary)
        values[f"{CHILDREN_PREFIX}{user_id}"] = str(children)
    user_setting_service.set_shared_settings(db, values, updated_by)
    return list_profiles(db)


def build(db: Session, year: int, today: date) -> dict:
    """`year` 귀속 점검(1월 1일~오늘, 지난해면 연말까지). 기준 미등록 해이거나 총급여가 0인 사람은 estimate가 None이다.
    가구에서 제거된 사람 명의의 사용액은 어디에도 넣지 않는다."""
    start, year_end = year_bounds(year)
    end = min(year_end, today)
    rule = CARD_DEDUCTION_RULES.get(year)
    usage = _usage_by_holder(db, start, end)
    people = []
    for profile in list_profiles(db):
        used = usage.get(profile["user_id"], Usage())
        result = None
        if rule is not None and profile["salary"] > 0:
            result = estimate(rule, profile["salary"], profile["children"], used.credit, used.debit)
        people.append({**profile, "usage": used.as_dict(), "estimate": result})
    return {
        "year": year,
        "rule_registered": rule is not None,
        "as_of": end,
        "people": people,
        "unassigned": usage.get(None, Usage()).as_dict(),
    }
