"""가게별 지출 — 거래 메모를 가게 이름으로 묶어 "쿠팡에 한 해 얼마 썼나"를 답한다(절감 점검 › 소비).

가게 칸이 따로 없어 메모로 추정한다. 날짜 표기("넷플릭스 9월")와 지점("스타벅스 강남점")을 떼고 같은 이름끼리 묶고, 이름만
적은 메모가 있으면 그 이름으로 시작하는 메모("스타벅스강남R")도 합친다. 카드사가 줄여 적은 이름까지 맞추지는 않는다."""

import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session, aliased

from app.models.category import Category
from app.models.transaction import Transaction
from app.services.transaction_report_service import period_expense_filters
from app.utils.dates import month_bounds, parse_year_month, shift_month
from app.utils.money import whole_won

MAX_ITEMS = 30
# 이름으로 시작하는 메모를 합칠 때 그 이름의 최소 길이 — "쿠팡"이 "쿠팡이츠"를 삼키지 않게
_PREFIX_MIN_LENGTH = 3

_DATE_WORDS = re.compile(r"(?<!\S)(?:\d+\s*(?:월분|월|일|회차|회)\s*)+(?!\S)")
_BRANCH_WORD = re.compile(r"\s+(\S+점)$")
# "점"으로 끝나지만 지점이 아니라 가게 종류인 말
_SHOP_KINDS = ("반점", "서점", "매점", "상점", "백화점", "편의점", "음식점", "전문점", "할인점", "면세점")


@dataclass
class _Group:
    amount: Decimal = Decimal("0")
    count: int = 0
    memos: Counter = field(default_factory=Counter)  # 원문 메모 → 건수
    labels: set[str] = field(default_factory=set)
    categories: Counter = field(default_factory=Counter)


def merchant_label(memo: str) -> str:
    """메모에서 날짜 표기와 지점을 뗀 가게 이름. 떼고 남는 게 없으면 원문."""
    text = " ".join(memo.split())
    label = " ".join(_DATE_WORDS.sub(" ", text).split())
    branch = _BRANCH_WORD.search(label)
    if branch and not branch.group(1).endswith(_SHOP_KINDS) and branch.start() >= 2:
        label = label[: branch.start()]
    return label or text


def _key(label: str) -> str:
    return re.sub(r"[\W_]+", "", label).casefold() or label


def _merge_by_prefix(keys: set[str]) -> dict[str, str]:
    """키 → 합칠 키. 이름만 적은 키가 있으면 그 이름으로 시작하는 키를 거기로 보낸다(숫자가 이어지면 다른 가게 — 이마트24)."""
    target = {}
    for key in keys:
        target[key] = next(
            (
                key[:end]
                for end in range(_PREFIX_MIN_LENGTH, len(key))
                if key[:end] in keys and not key[end].isdigit()
            ),
            key,
        )
    return target


def _name(group: _Group) -> str:
    """보여 주고 가계부 검색에도 쓰는 이름 — 묶인 메모를 가장 많이 포함하는(같으면 짧은) 것."""

    def rank(label: str) -> tuple:
        covered = sum(n for memo, n in group.memos.items() if label.casefold() in memo.casefold())
        return -covered, len(label), label

    return min(group.labels, key=rank)


def build(
    db: Session, year_month: str, months: int, *, owner: uuid.UUID | Literal["shared"] | None = None
) -> dict:
    """`year_month`까지 `months`개월의 가게별 지출(많이 쓴 순 `MAX_ITEMS`곳). 저축·투자는 빼고 환불은 원 거래의 가게에서
    뺀다. 나눈 거래의 조각은 메모를 따로 적었어도 나누기 전 거래의 가게에서 한 번에 낸 돈으로 본다. 건수는 환불과 조각을
    세지 않는다. 메모 없는 지출은 따로 합만 준다."""
    anchor = parse_year_month(year_month)
    date_from, date_to = shift_month(anchor, 1 - months), month_bounds(anchor)[1]
    original = aliased(Transaction)
    split_root = aliased(Transaction)  # 조각, 또는 환불한 조각의 나누기 전 거래
    memo = case(
        (split_root.id.isnot(None), split_root.description),
        (original.id.isnot(None), original.description),
        else_=Transaction.description,
    )
    is_visit = and_(Transaction.amount >= 0, Transaction.split_of_id.is_(None))
    query = (
        db.query(
            memo, Category.name, func.sum(Transaction.amount), func.count(case((is_visit, Transaction.id)))
        )
        .join(Category, Transaction.category_id == Category.id)
        .outerjoin(original, Transaction.refund_of_id == original.id)
        .outerjoin(split_root, func.coalesce(original.split_of_id, Transaction.split_of_id) == split_root.id)
        .filter(*period_expense_filters(date_from, date_to), Transaction.type == "expense")
        .group_by(memo, Category.name)
    )
    if owner == "shared":
        query = query.filter(Transaction.owner_user_id.is_(None))
    elif owner is not None:
        query = query.filter(Transaction.owner_user_id == owner)

    total = unlabeled_amount = Decimal("0")
    unlabeled_count = 0
    rows = []
    for text, category, amount, count in query.all():
        amount = amount or Decimal("0")
        total += amount
        if not (text or "").strip():
            unlabeled_amount += amount
            unlabeled_count += count
            continue
        label = merchant_label(text)
        rows.append((_key(label), label, text, category, amount, count))

    target = _merge_by_prefix({row[0] for row in rows})
    groups: dict[str, _Group] = defaultdict(_Group)
    for key, label, text, category, amount, count in rows:
        group = groups[target[key]]
        group.amount += amount
        group.count += count
        group.memos[text] += count
        group.labels.add(label)
        group.categories[category] += count

    for group in groups.values():
        if group.count == 0 and group.amount > 0:
            group.count = 1  # 나누기 전 거래는 다른 달·다른 사람 몫이고 조각만 들어왔다
    items = [
        {
            "name": _name(group),
            "category_name": max(group.categories.items(), key=lambda c: (c[1], c[0]))[0],
            "amount": group.amount,
            "count": group.count,
            "average_amount": whole_won(group.amount / group.count) if group.count else None,
        }
        for group in groups.values()
        if group.amount > 0
    ]
    items.sort(key=lambda item: (-item["amount"], item["name"]))
    return {
        "date_from": date_from,
        "date_to": date_to,
        "total_expense": total,
        "unlabeled_amount": unlabeled_amount,
        "unlabeled_count": unlabeled_count,
        "merchant_count": len(items),
        "items": items[:MAX_ITEMS],
    }
