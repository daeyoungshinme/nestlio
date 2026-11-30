"""부부 각자의 월 용돈 예산 — 사람마다 한 달 용돈액을 정하고, 그 사람이 실제로 쓴(owner_user_id) 변동·비정기
지출을 실적으로 본다. 공통 지출(owner 없음)·고정비·저축은 용돈이 아니다(고정비는 정해진 돈, 저축은 모으는 돈).

용돈액은 가구 공유 설정(`user_settings`, 키 `allowance:<user id>`)에 둔다 — 서로의 용돈을 함께 정하고 보는 게
부부 가계부의 목적이라 개인 비밀 설정이 아니다. 0(또는 미설정)이면 그 사람은 용돈 예산을 쓰지 않는다."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.errors import InvalidInputError
from app.models.user import User
from app.services import coaching_settings_service, transaction_report_service, user_service, user_setting_service
from app.utils.dates import month_bounds, parse_year_month
from app.utils.plan_status import pct_of, status_from_pct

PREFIX = "allowance:"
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


def set_allowances(db: Session, values: dict[uuid.UUID, Decimal], updated_by: uuid.UUID) -> dict[uuid.UUID, Decimal]:
    """사람별 용돈액 저장. 가구 구성원이 아닌(없거나 제거된) 사용자면 400 — 한 번의 커밋으로 다 저장하거나 하나도 안 한다."""
    for user_id in values:
        if user_service.get_active_user(db, user_id) is None:
            raise AllowanceUserNotFoundError("가구 구성원을 찾을 수 없습니다.")
    user_setting_service.set_shared_settings(
        db, {f"{PREFIX}{user_id}": str(amount) for user_id, amount in values.items()}, updated_by
    )
    return get_allowances(db)


def list_allowances(db: Session) -> list[dict]:
    """설정 화면용 — 현재 구성원마다 {user_id, display_name, amount}, 이름순."""
    users = user_service.list_users(db)
    names = {u.id: u.display_name for u in users}
    return [
        {"user_id": user_id, "display_name": names[user_id], "amount": amount}
        for user_id, amount in sorted(get_allowances(db, users).items(), key=lambda kv: names[kv[0]])
    ]


def spent_by_owner(db: Session, start: date, end: date) -> dict[uuid.UUID, Decimal]:
    """기간 중 사람별 용돈 실적 — 그 사람이 쓴(owner) 변동·비정기 지출, 저축 제외."""
    return transaction_report_service.expense_by_owner(db, start, end, category_types=ALLOWANCE_CATEGORY_TYPES)


def month_status(db: Session, year_month: str) -> list[dict]:
    """용돈을 정한 사람마다 그 달 {용돈, 쓴 돈, 남은 돈, %, 상태}. 상태는 가구 예산 임계값(경고·위험 %)을 그대로 쓴다 —
    계획 화면의 카테고리 예산과 같은 기준이라 "용돈 80%"와 "식비 80%"가 같은 색으로 보인다."""
    users = user_service.list_users(db)
    allowances = {uid: amount for uid, amount in get_allowances(db, users).items() if amount > 0}
    if not allowances:
        return []
    start, end = month_bounds(parse_year_month(year_month))
    spent = spent_by_owner(db, start, end)
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    names = {u.id: u.display_name for u in users}
    rows = []
    for user_id, allowance in allowances.items():
        used = spent.get(user_id, Decimal("0"))
        pct = pct_of(used, allowance) or 0.0
        rows.append(
            {
                "user_id": user_id,
                "display_name": names[user_id],
                "allowance": allowance,
                "spent": used,
                "remaining": allowance - used,
                "pct": pct,
                "status": status_from_pct(pct, warn_pct, critical_pct),
            }
        )
    return sorted(rows, key=lambda r: r["display_name"])
