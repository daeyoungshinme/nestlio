"""연말정산 간소화 대조 — 홈택스 간소화 자료(1월 15일에 열린다)의 사람별 금액을 적어 두고 앱 추정과 견준다.

가구 공유 설정(`user_settings`)에 사람·연도별 키 `tax_simplified:<year>:<user id>`로 JSON(`{항목: "금액" | null}`)을 둔다
(`allowance:`·`home_hidden:`과 같은 사람별 패턴). 앱 값은 각 공제 점검의 집계를 그대로 쓴다 — 여기서 다시 세지 않는다:
카드는 `card_deduction_service`(카드 명의자), 의료비는 `medical_credit_service`(낸 사람), 연금은
`pension_credit_service`(상품 명의자). 대중교통·전통시장은 앱이 모르므로 신용카드·체크카드 합으로만 받는다.
안내 전용 — 가계부를 고치지 않는다."""

import json
import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import InvalidInputError
from app.models.card import Card
from app.models.category import Category
from app.models.transaction import Transaction
from app.services import (
    card_deduction_service,
    medical_credit_service,
    pension_credit_service,
    request_cache,
    transaction_report_service,
    user_service,
    user_setting_service,
)
from app.utils.dates import year_bounds

PREFIX = "tax_simplified:"
TaxSimplifiedField = Literal["credit", "debit_cash", "medical", "pension"]
FIELDS: tuple[TaxSimplifiedField, ...] = ("credit", "debit_cash", "medical", "pension")
# 이만큼 넘게 다르면 화면이 강조한다 — 그 밑은 반올림·수수료·환불 시점 차이로 흔히 난다.
MISMATCH_WON = Decimal("10000")
_ZERO = Decimal("0")

Direction = Literal["match", "app_short", "app_over"]


class TaxSimplifiedUserNotFoundError(InvalidInputError):
    pass


def _key(year: int, user_id: uuid.UUID) -> str:
    return f"{PREFIX}{year}:{user_id}"


def _parse(raw: str | None) -> dict[str, Decimal | None]:
    """저장값 → {항목: 금액 | None}. 없거나 손상된 값은 모두 None(아직 안 적음)."""
    empty: dict[str, Decimal | None] = dict.fromkeys(FIELDS)
    if not raw:
        return empty
    try:
        saved = json.loads(raw)
    except ValueError:
        return empty
    if not isinstance(saved, dict):
        return empty
    for name in FIELDS:
        value = saved.get(name)
        if value is None:
            continue
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError):
            continue
        if amount.is_finite() and amount >= 0:
            empty[name] = amount
    return empty


def get_entries(db: Session, year: int, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Decimal | None]]:
    raw = user_setting_service.get_shared_settings(db, [_key(year, uid) for uid in user_ids])
    return {uid: _parse(raw.get(_key(year, uid))) for uid in user_ids}


def set_entry(
    db: Session, year: int, user_id: uuid.UUID, values: dict[str, Decimal | None], updated_by: uuid.UUID
) -> None:
    """그 사람·그해의 간소화 금액을 통째로 바꾼다(빈 칸은 None). 가구 구성원이 아니면 400."""
    if user_service.get_active_user(db, user_id) is None:
        raise TaxSimplifiedUserNotFoundError("가구 구성원을 찾을 수 없습니다.")
    payload = {name: (None if values.get(name) is None else str(values[name])) for name in FIELDS}
    user_setting_service.set_shared_setting(db, _key(year, user_id), json.dumps(payload), updated_by)


def compare(simplified: Decimal | None, app: Decimal) -> tuple[Decimal | None, Direction | None]:
    """차이 = 간소화 − 앱. 1만 원 넘게 간소화가 크면 앱에 덜 적힌 것(`app_short`), 앱이 크면 `app_over`."""
    if simplified is None:
        return None, None
    diff = simplified - app
    if diff >= MISMATCH_WON:
        return diff, "app_short"
    if diff <= -MISMATCH_WON:
        return diff, "app_over"
    return diff, "match"


def _card_usage(db: Session, start: date, end: date) -> dict[uuid.UUID, list[dict]]:
    """명의자별 카드마다 그해 공제 대상 사용액(카드 공제 점검과 같은 제외 기준) — 카드사별 간소화 금액과 견주라고."""
    rows = (
        db.query(
            Card.id,
            Card.name,
            Card.owner_user_id,
            Category.name,
            Category.benchmark_group,
            Category.is_debt,
            func.sum(Transaction.amount),
        )
        .select_from(Transaction)
        .join(Card, Transaction.card_id == Card.id)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *transaction_report_service.period_expense_filters(start, end),
            Transaction.type == "expense",
            Card.owner_user_id.isnot(None),
            Transaction.payment_method.in_(("credit_card", "debit_card")),
        )
        .group_by(Card.id, Card.name, Card.owner_user_id, Category.name, Category.benchmark_group, Category.is_debt)
        .all()
    )
    totals: dict[int, Decimal] = defaultdict(lambda: _ZERO)
    meta: dict[int, tuple[str, uuid.UUID]] = {}
    for card_id, card_name, owner_id, name, benchmark_group, is_debt, amount in rows:
        meta[card_id] = (card_name, owner_id)
        if not card_deduction_service.is_excluded_category(name, benchmark_group, is_debt):
            totals[card_id] += amount
    by_owner: dict[uuid.UUID, list[dict]] = defaultdict(list)
    for card_id, (card_name, owner_id) in meta.items():
        by_owner[owner_id].append({"card_id": card_id, "name": card_name, "spent": max(totals[card_id], _ZERO)})
    for cards in by_owner.values():
        cards.sort(key=lambda c: (-c["spent"], c["name"]))
    return by_owner


@request_cache.scoped
def build(db: Session, year: int, today: date) -> dict:
    """`year` 귀속 대조(1월 1일~오늘, 지난해면 연말까지). 사람마다 항목별 간소화·앱·차이와 명의 카드별 사용액."""
    start, year_end = year_bounds(year)
    end = min(year_end, today)
    card = card_deduction_service.build(db, year, today)
    medical = {p["user_id"]: p for p in medical_credit_service.build(db, year, today)["people"]}
    pension = {p["user_id"]: p for p in pension_credit_service.build(db, year, today)["people"]}
    entries = get_entries(db, year, [p["user_id"] for p in card["people"]])
    cards = _card_usage(db, start, end)
    people = []
    for person in card["people"]:
        uid = person["user_id"]
        usage = person["usage"]
        app_values = {
            "credit": usage["credit"],
            "debit_cash": usage["debit"] + usage["cash"],
            "medical": medical[uid]["own_paid"] + medical[uid]["family_paid"] if uid in medical else _ZERO,
            "pension": pension[uid]["pension_paid"] + pension[uid]["irp_paid"] if uid in pension else _ZERO,
        }
        saved = entries[uid]
        items = []
        for name in FIELDS:
            diff, direction = compare(saved[name], app_values[name])
            items.append(
                {"key": name, "simplified": saved[name], "app": app_values[name], "diff": diff, "direction": direction}
            )
        people.append(
            {
                "user_id": uid,
                "display_name": person["display_name"],
                "entered": any(v is not None for v in saved.values()),
                "items": items,
                "cards": cards.get(uid, []),
            }
        )
    unassigned = card["unassigned"]
    return {
        "year": year,
        "as_of": end,
        "people": people,
        "unassigned_card_spent": unassigned["credit"] + unassigned["debit"],
    }
