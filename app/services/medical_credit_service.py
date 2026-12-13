"""의료비 세액공제 점검 — 총급여 3% 문턱의 어디쯤인지, 지금까지 낸 의료비로 세금이 얼마나 줄어드는지 추정한다.

공제는 **돈을 낸 사람**이 받는다(맞벌이 배우자의 의료비도 나이·소득과 무관하게 대상). 낸 사람은 카드 명의자 → 결제계좌
소유자 → (둘 다 없으면) 쓴 사람으로 보고, 명의자 없는 카드·공동 계좌로 낸 돈은 `unassigned`로 따로 알린다. 쓴 사람이 낸
사람 본인이면 한도가 없는 본인 의료비, 아니면(배우자·공통) 가족 의료비다. 계산(`estimate`)은 순수 함수다."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.constants.medical_credit import (
    MEDICAL_BENCHMARK_GROUP,
    MEDICAL_CREDIT_RULES,
    MEDICAL_NAME_KEYWORDS,
    NOT_MEDICAL_NAME_KEYWORDS,
    MedicalCreditRule,
)
from app.constants.pension_credit import LOCAL_TAX_MULTIPLIER
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import card_deduction_service, transaction_report_service
from app.utils.dates import year_bounds
from app.utils.money import whole_won

_ZERO = Decimal("0")


@dataclass(frozen=True)
class MedicalEstimate:
    threshold: Decimal
    remaining_to_threshold: Decimal
    refund: Decimal  # 지방소득세를 포함해 줄어드는 세금


def estimate(rule: MedicalCreditRule, salary: Decimal, own: Decimal, family: Decimal) -> MedicalEstimate:
    """문턱은 한도가 있는 가족 의료비부터 채우고, 모자란 만큼만 본인 의료비에서 뺀다(법 제59조의4 ② 1·2호)."""
    # 지난해 낸 것을 올해 환불하면 누계가 음수일 수 있다.
    own, family = max(own, _ZERO), max(family, _ZERO)
    threshold = whole_won(salary * rule.threshold_rate)
    family_credited = min(max(family - threshold, _ZERO), rule.family_limit)
    own_credited = max(own - max(threshold - family, _ZERO), _ZERO)
    return MedicalEstimate(
        threshold=threshold,
        remaining_to_threshold=max(threshold - own - family, _ZERO),
        refund=whole_won((family_credited + own_credited) * rule.rate * LOCAL_TAX_MULTIPLIER),
    )


def is_medical_category(name: str, benchmark_group: str | None) -> bool:
    if any(keyword in name for keyword in NOT_MEDICAL_NAME_KEYWORDS):
        return False
    return benchmark_group == MEDICAL_BENCHMARK_GROUP or any(keyword in name for keyword in MEDICAL_NAME_KEYWORDS)


def build(db: Session, year: int, today: date) -> dict:
    """`year` 귀속 점검(1월 1일~오늘, 지난해면 연말까지). 기준 미등록 해이거나 총급여가 0인 사람은 estimate가 None이다.
    가구에서 제거된 사람이 낸 돈은 어디에도 넣지 않는다."""
    start, year_end = year_bounds(year)
    rule = MEDICAL_CREDIT_RULES.get(year)
    payer = case(
        (Transaction.card_id.isnot(None), Card.owner_user_id),
        (Transaction.account_id.isnot(None), Account.owner_user_id),
        else_=Transaction.owner_user_id,
    )
    rows = (
        db.query(payer, Transaction.owner_user_id, Category.name, Category.benchmark_group, func.sum(Transaction.amount))
        .select_from(Transaction)
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(Card, Transaction.card_id == Card.id)
        .outerjoin(Account, Transaction.account_id == Account.id)
        .filter(
            *transaction_report_service.period_expense_filters(start, min(year_end, today)),
            Transaction.type == "expense",
        )
        .group_by(payer, Transaction.owner_user_id, Category.name, Category.benchmark_group)
        .all()
    )
    own: dict[uuid.UUID, Decimal] = defaultdict(lambda: _ZERO)
    family: dict[uuid.UUID, Decimal] = defaultdict(lambda: _ZERO)
    categories: dict[str, Decimal] = defaultdict(lambda: _ZERO)
    unassigned = _ZERO
    profiles = card_deduction_service.list_profiles(db)
    members = {profile["user_id"] for profile in profiles}
    for payer_id, spender_id, name, benchmark_group, amount in rows:
        if not is_medical_category(name, benchmark_group) or (payer_id is not None and payer_id not in members):
            continue
        categories[name] += amount
        if payer_id is None:
            unassigned += amount
        elif payer_id == spender_id:
            own[payer_id] += amount
        else:
            family[payer_id] += amount
    people = []
    for profile in profiles:
        mine, others = own[profile["user_id"]], family[profile["user_id"]]
        result = None
        if rule is not None and profile["salary"] > 0:
            result = estimate(rule, profile["salary"], mine, others)
        people.append(
            {
                "user_id": profile["user_id"],
                "display_name": profile["display_name"],
                "own_paid": max(mine, _ZERO),
                "family_paid": max(others, _ZERO),
                "estimate": result,
            }
        )
    ranked = sorted(((n, a) for n, a in categories.items() if a > 0), key=lambda kv: (-kv[1], kv[0]))
    return {
        "year": year,
        "rule_registered": rule is not None,
        "can_still_pay": today <= year_end,
        "people": people,
        "unassigned": max(unassigned, _ZERO),
        "categories": [{"category_name": name, "amount": amount} for name, amount in ranked],
    }
