"""부부 각자의 월 용돈 예산 — 사람마다 한 달 용돈액을 정하고, 그 사람이 실제로 쓴(owner_user_id) 변동·비정기
지출을 실적으로 본다. 공통 지출(owner 없음)·고정비·저축은 용돈이 아니다(고정비는 정해진 돈, 저축은 모으는 돈).

용돈액은 가구 공유 설정(`user_settings`, 키 `allowance:<user id>`)에 둔다 — 서로의 용돈을 함께 정하고 보는 게
부부 가계부의 목적이라 개인 비밀 설정이 아니다. 0(또는 미설정)이면 그 사람은 용돈 예산을 쓰지 않는다.

달마다 금액(`allowance_history:<user id>`, JSON `{"*": 기록 전 금액, "YYYY-MM": 그 달부터 금액}`): 금액을 바꾸면 **그 달부터**
새 금액이고 지난 달은 그때 금액 그대로다(부부 정산 비율 `settlement_share:`처럼 다음 변경 전까지). 기록이 처음 생길 때 바꾸기
전 금액을 `"*"`(그 전 모든 달)로 남긴다. 기록이 없으면(이 기능 전에 정한 금액) 모든 달이 지금 금액이다. 지금 금액 키
`allowance:`는 그대로 둔다 — 설정 화면이 읽는 "지금 금액"이다.

이월(`allowance_rollover:<user id>`, "1"이면 켬): 이번 달 용돈 = 그 달 용돈 + (지난달 용돈 − 지난달 쓴 돈), 0원 아래로 안
내려가고 한 달 치만 넘긴다(카테고리 예산 이월과 같은 규칙). 지난달 용돈이 없었으면(0원) 넘길 것도 없다. 이월 여부는 달마다
기록하지 않는다(지금 값)."""

import json
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.errors import InvalidInputError
from app.models.user import User
from app.services import coaching_settings_service, transaction_report_service, user_service, user_setting_service
from app.utils.dates import month_bounds, parse_year_month, shift_month, today_kst, year_month_str
from app.utils.plan_status import pct_of, status_from_pct

PREFIX = "allowance:"
ROLLOVER_PREFIX = "allowance_rollover:"
HISTORY_PREFIX = "allowance_history:"
# 기록이 생기기 전 모든 달의 금액
BEFORE_HISTORY = "*"
# 용돈 실적에 넣는 카테고리 유형 — 고정비(월세·보험료 등)는 각자 쓴 돈이어도 용돈이 아니다.
ALLOWANCE_CATEGORY_TYPES = ("variable", "irregular")


class AllowanceUserNotFoundError(InvalidInputError):
    pass


def _parse_amount(raw: str) -> Decimal:
    amount = Decimal(raw)
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"invalid allowance {raw!r}")
    return amount


def get_allowances(db: Session, users: list[User] | None = None) -> dict[uuid.UUID, Decimal]:
    """현재 구성원 → 월 용돈액(미설정이면 0). 손상된 값(음수·NaN 포함)도 0. 구성원을 이미 읽었으면 `users`로 넘긴다."""
    if users is None:
        users = user_service.list_users(db)
    saved = user_setting_service.get_overrides(
        db, PREFIX, [str(u.id) for u in users], parse=_parse_amount, default=lambda _field: Decimal("0")
    )
    return {u.id: saved[str(u.id)] for u in users}


def _parse_flag(raw: str) -> bool:
    if raw not in ("0", "1"):
        raise ValueError(f"invalid rollover {raw!r}")
    return raw == "1"


def get_rollovers(db: Session, users: list[User] | None = None) -> dict[uuid.UUID, bool]:
    """현재 구성원 → 남은 용돈을 다음 달로 넘기는지(미설정·손상 값은 끔)."""
    if users is None:
        users = user_service.list_users(db)
    saved = user_setting_service.get_overrides(
        db, ROLLOVER_PREFIX, [str(u.id) for u in users], parse=_parse_flag, default=lambda _field: False
    )
    return {u.id: saved[str(u.id)] for u in users}


def set_allowances(
    db: Session,
    values: dict[uuid.UUID, Decimal],
    updated_by: uuid.UUID,
    rollovers: dict[uuid.UUID, bool] | None = None,
    *,
    today: date | None = None,
) -> dict[uuid.UUID, Decimal]:
    """사람별 용돈액(과 이월 여부 — `rollovers`에 없는 사람은 그대로) 저장. 가구 구성원이 아닌(없거나 제거된) 사용자면
    400 — 한 번의 커밋으로 다 저장하거나 하나도 안 한다. 금액이 바뀐 사람만 `today`가 있는 달부터 새 금액으로 기록한다."""
    rollovers = rollovers or {}
    for user_id in {*values, *rollovers}:
        if user_service.get_active_user(db, user_id) is None:
            raise AllowanceUserNotFoundError("가구 구성원을 찾을 수 없습니다.")
    entries = {f"{PREFIX}{user_id}": str(amount) for user_id, amount in values.items()}
    changed = _changed_users(db, values)
    if changed:
        this_month = year_month_str(today or today_kst())
        users = [u for u in user_service.list_users(db) if u.id in changed]
        current = get_allowances(db, users)
        histories = get_histories(db, users)
        for user_id in changed:
            history = dict(histories[user_id])
            if not history:
                history[BEFORE_HISTORY] = current[user_id]  # 지난 달들은 바꾸기 전 금액 그대로
            history[this_month] = values[user_id]
            entries[f"{HISTORY_PREFIX}{user_id}"] = json.dumps({k: str(v) for k, v in sorted(history.items())})
    entries.update({f"{ROLLOVER_PREFIX}{user_id}": "1" if on else "0" for user_id, on in rollovers.items()})
    user_setting_service.set_shared_settings(db, entries, updated_by)
    return get_allowances(db)


def _parse_history(raw: str) -> dict[str, Decimal]:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"invalid allowance history {raw!r}")
    history = {}
    for key, value in data.items():
        if key != BEFORE_HISTORY:
            parse_year_month(key)  # 틀린 달이면 ValueError — 기록 전체를 버린다
        history[key] = _parse_amount(str(value))
    return history


def get_histories(db: Session, users: list[User]) -> dict[uuid.UUID, dict[str, Decimal]]:
    """구성원 → 달별 금액 기록(없거나 손상되면 빈 기록 — 모든 달이 지금 금액)."""
    saved = user_setting_service.get_overrides(
        db, HISTORY_PREFIX, [str(u.id) for u in users], parse=_parse_history, default=lambda _field: {}
    )
    return {u.id: saved[str(u.id)] for u in users}


def amount_for(history: dict[str, Decimal], year_month: str, current: Decimal) -> Decimal:
    """그 달의 용돈 — 그 달 이하에서 가장 늦게 바꾼 금액, 그 전이면 기록 전 금액(`"*"`), 기록이 없으면 지금 금액."""
    months = [m for m in history if m != BEFORE_HISTORY and m <= year_month]
    if months:
        return history[max(months)]
    return history.get(BEFORE_HISTORY, current)


def allowances_for_month(db: Session, year_month: str, users: list[User] | None = None) -> dict[uuid.UUID, Decimal]:
    """구성원 → 그 달 용돈(달별 기록 기준). 통장 구성 배분표·용돈 현황이 쓴다."""
    if users is None:
        users = user_service.list_users(db)
    current = get_allowances(db, users)
    histories = get_histories(db, users)
    return {u.id: amount_for(histories[u.id], year_month, current[u.id]) for u in users}


def _changed_users(db: Session, values: dict[uuid.UUID, Decimal]) -> set[uuid.UUID]:
    """지금 금액과 다른 금액을 보낸 사람 — 같은 금액을 다시 저장하면(설정 화면은 두 사람을 함께 보낸다) 기록하지 않는다."""
    if not values:
        return set()
    current = get_allowances(db)
    return {user_id for user_id, amount in values.items() if amount != current.get(user_id, Decimal("0"))}


def list_allowances(db: Session) -> list[dict]:
    """설정 화면용 — 현재 구성원마다 {user_id, display_name, amount, rollover}, 이름순."""
    users = user_service.list_users(db)
    names = {u.id: u.display_name for u in users}
    rollovers = get_rollovers(db, users)
    return [
        {"user_id": user_id, "display_name": names[user_id], "amount": amount, "rollover": rollovers[user_id]}
        for user_id, amount in sorted(get_allowances(db, users).items(), key=lambda kv: names[kv[0]])
    ]


def spent_by_owner(db: Session, start: date, end: date) -> dict[uuid.UUID, Decimal]:
    """기간 중 사람별 용돈 실적 — 그 사람이 쓴(owner) 변동·비정기 지출, 저축 제외."""
    return transaction_report_service.expense_by_owner(db, start, end, category_types=ALLOWANCE_CATEGORY_TYPES)


def month_status(db: Session, year_month: str) -> list[dict]:
    """용돈을 정한 사람마다 그 달 {용돈(이월 반영), 정한 용돈, 이월액, 쓴 돈, 남은 돈, %, 상태}. 상태는 가구 예산
    임계값(경고·위험 %)을 그대로 쓴다 — 계획 화면의 카테고리 예산과 같은 기준이라 "용돈 80%"와 "식비 80%"가 같은 색으로
    보인다. 이월을 켠 사람이 없으면 지난달은 읽지 않는다. 이월로 용돈이 0원이 된 달에 쓰면 100%(넘음)다."""
    users = user_service.list_users(db)
    month = parse_year_month(year_month)
    current = get_allowances(db, users)
    histories = get_histories(db, users)
    allowances = {
        u.id: amount for u in users if (amount := amount_for(histories[u.id], year_month, current[u.id])) > 0
    }
    if not allowances:
        return []
    prev_month = year_month_str(shift_month(month, -1))
    start, end = month_bounds(month)
    spent = spent_by_owner(db, start, end)
    rollovers = {uid for uid, on in get_rollovers(db, users).items() if on and uid in allowances}
    prev_spent: dict[uuid.UUID, Decimal] = {}
    if rollovers:
        prev_start, prev_end = month_bounds(shift_month(month, -1))
        prev_spent = spent_by_owner(db, prev_start, prev_end)
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    names = {u.id: u.display_name for u in users}
    rows = []
    for user_id, base in allowances.items():
        # 지난달 용돈은 그달 금액으로 — 지난달에 용돈이 없었으면(처음 정한 달) 넘길 것도 없다
        prev_base = amount_for(histories[user_id], prev_month, current[user_id])
        carried = prev_base - prev_spent.get(user_id, Decimal("0")) if user_id in rollovers and prev_base > 0 else None
        allowance = max(base + (carried or 0), Decimal("0"))
        used = spent.get(user_id, Decimal("0"))
        pct = pct_of(used, allowance) or 0.0
        rows.append(
            {
                "user_id": user_id,
                "display_name": names[user_id],
                "allowance": allowance,
                "base_allowance": base,
                "carried": carried,
                "spent": used,
                "remaining": allowance - used,
                "pct": pct,
                "status": status_from_pct(pct, warn_pct, critical_pct),
            }
        )
    return sorted(rows, key=lambda r: r["display_name"])
