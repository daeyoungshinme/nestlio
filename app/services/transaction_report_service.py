import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import exists, func, not_, or_, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.tag import Tag, transaction_tags
from app.models.transaction import Transaction
from app.services import request_cache, user_service
from app.utils.dates import recent_month_starts, span_bounds
from app.utils.money import parse_won, whole_won


def _period_filters(date_from: date, date_to: date):
    """기간 내 거래 필터 (저축상품 연결 여부 무관)."""
    return (
        Transaction.transaction_date >= date_from,
        Transaction.transaction_date <= date_to,
    )


def is_savings_transaction():
    """저축·투자로 보는 거래 조건 — 저축상품이 연결됐거나 **저축 카테고리**(`Category.is_savings`)인 거래.
    상품 없이 저축 카테고리로 들어온 거래(CSV 가져오기·예전 반복거래)도 지출이 아니라 저축이다 — 가계부 화면
    (`category.is_savings`)과 같은 기준. Category 조인 여부와 상관없이 쓰도록 서브쿼리로 판정한다."""
    savings_category_ids = select(Category.id).where(Category.is_savings.is_(True))
    return or_(Transaction.savings_product_id.isnot(None), Transaction.category_id.in_(savings_category_ids))


def period_expense_filters(date_from: date, date_to: date):
    """집계 쿼리 공통 필터: 기간 내 + 저축·투자가 아닌(=순수 수입/지출) 거래(`is_savings_transaction` 참고).
    `db.query(...).filter(*period_expense_filters(a, b), 추가조건)` 형태로 쓴다."""
    return (*_period_filters(date_from, date_to), not_(is_savings_transaction()))


def empty_totals() -> dict:
    return {
        "income": Decimal("0"),
        "expense": Decimal("0"),
        "fixed": Decimal("0"),
        "variable": Decimal("0"),
        "irregular": Decimal("0"),
    }


# `category_row`가 받는 카테고리 칸 — 순서가 인자 순서다. 칸을 늘리면 이것과 `category_row`만 고친다(조회 3곳이 공유).
CATEGORY_ROW_COLUMNS = (
    Category.id,
    Category.name,
    Category.color,
    Category.type,
    Category.is_discretionary,
    Category.is_debt,
    Category.benchmark_group,
)


def category_row(cat_id, name, color, cat_type, is_discretionary, is_debt, benchmark_group, amount) -> dict:
    """category_breakdown 계열이 공통으로 반환하는 카테고리별 합계 행(`CATEGORY_ROW_COLUMNS` + 금액)."""
    return {
        "category_id": cat_id,
        "name": name,
        "color": color,
        "type": cat_type,
        "is_discretionary": is_discretionary,
        "is_debt": is_debt,
        "benchmark_group": benchmark_group,
        "amount": amount or Decimal("0"),
    }


def list_filter_conditions(
    *,
    category_id: int | None = None,
    type_: str | None = None,
    user_id: uuid.UUID | None = None,
    q: str | None = None,
    owner: uuid.UUID | Literal["shared"] | None = None,
    account_id: int | None = None,
    card_id: int | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    source: str | None = None,
    savings: bool | None = None,
    category_type: str | None = None,
    tag_id: int | None = None,
) -> list:
    """가계부 목록·합계 공용 필터 조건 — 목록(transaction_service.list_transactions)과 그 아래 합계(period_totals)가
    같은 집합을 보게 한 곳에서 만든다. `q`가 있으면 호출자가 Category를 조인해 둔다.
    - `user_id`는 기록한 사람, `owner`는 실제로 쓴 사람(사용자 id 또는 "shared" = 공통) — 부부별 집계와 같은 축.
    - `account_id`는 거래가 빠져나간 계좌라 그 계좌를 결제계좌로 둔 카드 거래도 포함한다.
    - 금액 범위는 절댓값 기준(환불 2,000원도 "1,000~3,000원"에 걸린다 — 화면도 환불을 양수로 보여 준다).
    - `savings`는 True면 저축·투자 거래만, False면 뺀다(`is_savings_transaction` — 가계부의 "저축"/"지출" 구분과 같다).
      `category_type`은 카테고리 유형(고정·변동·비정기). 둘 다 서브쿼리라 Category 조인과 무관하다 — 전체 기간 검색이
      최근 500건으로 자르기 **전에** 걸러야 해서 서버에 둔다(화면에서 거르면 오래된 결과가 빠진다).
    - `tag_id`는 그 태그가 붙은 거래(서브쿼리라 거래 행이 곱해지지 않는다)."""
    conditions = []
    if category_id is not None:
        conditions.append(Transaction.category_id == category_id)
    if type_ is not None:
        conditions.append(Transaction.type == type_)
    if user_id is not None:
        conditions.append(Transaction.user_id == user_id)
    if q and q.strip():
        conditions.append(search_condition(q))
    if owner == "shared":
        conditions.append(Transaction.owner_user_id.is_(None))
    elif owner is not None:
        conditions.append(Transaction.owner_user_id == owner)
    if account_id is not None:
        conditions.append(Transaction.account_id == account_id)
    if card_id is not None:
        conditions.append(Transaction.card_id == card_id)
    if min_amount is not None:
        conditions.append(func.abs(Transaction.amount) >= min_amount)
    if max_amount is not None:
        conditions.append(func.abs(Transaction.amount) <= max_amount)
    if source is not None:
        conditions.append(Transaction.source == source)
    if savings is True:
        conditions.append(is_savings_transaction())
    elif savings is False:
        conditions.append(not_(is_savings_transaction()))
    if category_type is not None:
        conditions.append(Transaction.category_id.in_(select(Category.id).where(Category.type == category_type)))
    if tag_id is not None:
        conditions.append(
            Transaction.id.in_(select(transaction_tags.c.transaction_id).where(transaction_tags.c.tag_id == tag_id))
        )
    return conditions


@request_cache.memoized
def period_totals(db: Session, date_from: date, date_to: date, **filters) -> dict:
    """Income / expense / fixed / variable / irregular totals for a date range.

    선택 필터(`list_filter_conditions`의 키워드)는 transaction_service.list_transactions와 같은 의미다 — 가계부 목록
    아래 합계가 검색/필터된 목록과 같은 집합을 합산하도록(필터를 빼면 검색 중에도 기간 전체 합계가 나왔다)."""
    query = (
        db.query(Transaction.type, Category.type.label("cat_type"), func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .filter(*period_expense_filters(date_from, date_to), *list_filter_conditions(**filters))
    )
    return totals_from_rows(query.group_by(Transaction.type, Category.type).all())


def contains_pattern(text: str) -> str:
    """`text`를 포함하는 ILIKE 패턴(`escape="\\"`와 함께) — `%`·`_`를 글자 그대로 찾는다."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def search_condition(q: str):
    """가계부 검색어 조건(메모·카테고리 이름·태그 이름에 포함, 태그는 앞의 `#`를 떼고 본다. 금액처럼 적은 검색어는 금액이
    똑같은 거래도 — 환불은 양수로 본다) — 목록과 합계가 같은 집합을
    보게 한 곳에서 만든다. 호출자가 Category를 조인해 둔다. `%`·`_`는 글자 그대로 찾는다(이스케이프 안 하면 "50%"가
    "50"으로 시작하는 모든 메모와 맞는다). 태그는 EXISTS라 거래 행이 곱해지지 않는다."""
    like_of = contains_pattern
    text = q.strip()
    tagged = exists().where(
        transaction_tags.c.transaction_id == Transaction.id,
        transaction_tags.c.tag_id == Tag.id,
        Tag.name.ilike(like_of(text.lstrip("#").strip() or text), escape="\\"),
    )
    like = like_of(text)
    matches = [Transaction.description.ilike(like, escape="\\"), Category.name.ilike(like, escape="\\"), tagged]
    amount = parse_won(text)
    if amount is not None:
        matches.append(func.abs(Transaction.amount) == amount)
    return or_(*matches)


def totals_from_rows(rows) -> dict:
    """(거래 type, 카테고리 type, 금액) 행들 → period_totals 모양의 합계. 지출은 카테고리 type(고정/변동/비정기)
    섹션에도 더하고, savings = 수입 - 지출. 기간 합계(period_totals)와 월별 배치(transaction_trend_service)가 공유한다."""
    totals = empty_totals()
    for tx_type, cat_type, amount in rows:
        amount = amount or Decimal("0")
        totals[tx_type] = totals.get(tx_type, Decimal("0")) + amount
        if tx_type == "expense":
            totals[cat_type] = totals.get(cat_type, Decimal("0")) + amount
    totals["savings"] = totals["income"] - totals["expense"]
    return totals


def expense_by_owner(db: Session, date_from: date, date_to: date, *, category_types: tuple[str, ...]) -> dict:
    """기간 중 쓴 사람(owner)별 지출 합 — `category_types`(Category.type) 카테고리만, 공통(owner 없음)·저축 제외.
    용돈 실적(`allowance_service`)이 쓴다. 사람 → 합계, 쓴 게 없는 사람은 키가 없다."""
    rows = (
        db.query(Transaction.owner_user_id, func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            *period_expense_filters(date_from, date_to),
            Transaction.type == "expense",
            Transaction.owner_user_id.isnot(None),
            Category.type.in_(category_types),
        )
        .group_by(Transaction.owner_user_id)
        .all()
    )
    return {owner: amount or Decimal("0") for owner, amount in rows}


def totals_by_owner(db: Session, date_from: date, date_to: date) -> list[dict]:
    """Income/expense/savings/savings_investment totals per owner (Transaction.owner_user_id
    — who a transaction actually belongs to, tagged explicitly on entry; NULL = "공통" shared
    expense) for a date range. Unlike Transaction.user_id (the person who *recorded* the
    transaction), this reflects the real spending/earning party. Always includes
    every active household user plus the shared bucket, even with zero transactions in range,
    so spouses can be compared side by side at a glance."""
    income_expense_rows = (
        db.query(Transaction.owner_user_id, Transaction.type, func.sum(Transaction.amount))
        .filter(
            *period_expense_filters(date_from, date_to),
        )
        .group_by(Transaction.owner_user_id, Transaction.type)
        .all()
    )
    savings_investment_rows = (
        db.query(Transaction.owner_user_id, func.sum(Transaction.amount))
        .filter(
            *_period_filters(date_from, date_to),
            is_savings_transaction(),
        )
        .group_by(Transaction.owner_user_id)
        .all()
    )

    # 제거된 배우자도 과거 거래의 소유자로 남아 있으므로 이름 맵은 전체 사용자로, 기본 행(0원)은 현재 구성원만.
    all_users = user_service.all_users(db)
    all_display_names = {u.id: u.display_name for u in all_users}

    def _blank_entry(owner_id: uuid.UUID | None) -> dict:
        display_name = "공통" if owner_id is None else all_display_names.get(owner_id, "알 수 없음")
        return {
            "owner_user_id": owner_id,
            "display_name": display_name,
            "income": Decimal("0"),
            "expense": Decimal("0"),
            "savings_investment": Decimal("0"),
        }

    active_users = sorted((u for u in all_users if u.removed_at is None), key=lambda u: u.display_name)
    by_owner: dict[uuid.UUID | None, dict] = {u.id: _blank_entry(u.id) for u in active_users}
    by_owner[None] = _blank_entry(None)

    for owner_id, tx_type, amount in income_expense_rows:
        entry = by_owner.setdefault(owner_id, _blank_entry(owner_id))
        entry[tx_type] = amount or Decimal("0")
    for owner_id, amount in savings_investment_rows:
        entry = by_owner.setdefault(owner_id, _blank_entry(owner_id))
        entry["savings_investment"] = amount or Decimal("0")

    result = list(by_owner.values())
    for entry in result:
        entry["savings"] = entry["income"] - entry["expense"]
    return sorted(result, key=lambda r: (r["owner_user_id"] is None, r["display_name"]))


def rank_owner_contributions(owner_totals: list[dict]) -> list[dict] | None:
    """totals_by_owner() 결과에서 "공통" 항목을 제외한 실제 배우자 기여자가 2명 이상일 때만,
    savings 내림차순으로 정렬하고 단독 1위(동점이 아닐 때)에게 is_leader=True를 매긴 리스트를
    반환한다. 주간/월간 이메일 요약의 텍스트/HTML 버전이 이 정렬·리더 판정을 공유한다."""
    contributors = [o for o in owner_totals if o["owner_user_id"] is not None]
    if len(contributors) < 2:
        return None
    ranked = sorted(contributors, key=lambda o: o["savings"], reverse=True)
    sole_leader = ranked[0]["savings"] > ranked[1]["savings"]
    return [{**o, "is_leader": sole_leader and i == 0} for i, o in enumerate(ranked)]


def _category_breakdown_base_query(db: Session, date_from: date, date_to: date, type_: str):
    return (
        db.query(
            *CATEGORY_ROW_COLUMNS,
            func.sum(Transaction.amount),
        )
        .join(Transaction, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            *period_expense_filters(date_from, date_to),
        )
    )


def _rows_to_category_amounts(rows) -> list[dict]:
    return [category_row(*r) for r in rows]


@request_cache.memoized
def category_breakdown(
    db: Session, date_from: date, date_to: date, type_: str = "expense", user_id: uuid.UUID | None = None
) -> list[dict]:
    """user_id를 지정하면 해당 사용자가 *기록한* 거래만 집계한다 (가계부 페이지의 "기록자" 필터용).
    배우자 실제 소비 주체 기준 분리는 owner_user_id를 쓰는 category_breakdown_by_owner를 쓴다."""
    query = _category_breakdown_base_query(db, date_from, date_to, type_)
    if user_id is not None:
        query = query.filter(Transaction.user_id == user_id)
    rows = query.group_by(Category.id).order_by(func.sum(Transaction.amount).desc()).all()
    return _rows_to_category_amounts(rows)


def period_snapshot(db: Session, date_from: date, date_to: date) -> dict:
    """한 기간의 "합계·부부별·카테고리별 지출" 3종 세트 — 대시보드(dashboard_service.build), 월간 회고
    (build_retrospective = 월간 메일), 주간 메일이 같은 조합을 쓴다."""
    return {
        "totals": period_totals(db, date_from, date_to),
        "owner_totals": totals_by_owner(db, date_from, date_to),
        "breakdown": category_breakdown(db, date_from, date_to, "expense"),
    }


def category_breakdown_by_owner(
    db: Session,
    date_from: date,
    date_to: date,
    type_: str = "expense",
    owner: uuid.UUID | Literal["shared"] | None = None,
) -> list[dict]:
    """category_breakdown()과 동일한 형태를 반환하지만 Transaction.owner_user_id(거래가 실제로
    누구 몫인지, 입력 시 명시적으로 지정됨) 기준으로 필터한다. owner가 UUID면 그 배우자 몫만,
    "shared"면 공통 지출(owner_user_id IS NULL)만, None이면 가구 전체 합산(필터 없음)."""
    query = _category_breakdown_base_query(db, date_from, date_to, type_)
    if owner == "shared":
        query = query.filter(Transaction.owner_user_id.is_(None))
    elif owner is not None:
        query = query.filter(Transaction.owner_user_id == owner)
    rows = query.group_by(Category.id).order_by(func.sum(Transaction.amount).desc()).all()
    return _rows_to_category_amounts(rows)


def _category_breakdown_by_owner_batch(
    db: Session, date_from: date, date_to: date, type_: str
) -> dict[uuid.UUID | Literal["shared"], list[dict]]:
    """category_breakdown_by_owner()를 모든 owner에 대해 쿼리 1개로 배치 조회한 버전."""
    rows = (
        db.query(
            Transaction.owner_user_id,
            *CATEGORY_ROW_COLUMNS,
            func.sum(Transaction.amount),
        )
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.type == type_,
            *period_expense_filters(date_from, date_to),
        )
        .group_by(Transaction.owner_user_id, Category.id)
        .order_by(func.sum(Transaction.amount).desc())
        .all()
    )
    by_owner: dict[uuid.UUID | Literal["shared"], list[dict]] = {}
    for owner_id, *category_fields in rows:
        owner_key: uuid.UUID | Literal["shared"] = "shared" if owner_id is None else owner_id
        by_owner.setdefault(owner_key, []).append(category_row(*category_fields))
    return by_owner


def _trailing_average_by_owner_batch(
    db: Session, anchor: date, months: int = 3, type_: str = "expense"
) -> dict[uuid.UUID | Literal["shared"], dict[int, Decimal]]:
    """owner(배우자·"shared")별 카테고리 평균 — 직전 months개월(anchor 달 제외)을 쿼리 1개로 모아 owner마다
    나눈다(대시보드는 매 요청마다 필요). 분모는 가구 평균(transaction_trend_service.trailing_average_by_category
    기본값)과 같은 고정 months라 부부별 값과 가구 값이 같은 기준으로 비교된다."""
    month_starts = recent_month_starts(anchor, months, include_anchor=False)
    if not month_starts:
        return {}
    range_start, range_end = span_bounds(month_starts)
    rows = (
        db.query(Transaction.owner_user_id, Transaction.category_id, Transaction.amount)
        .filter(
            Transaction.type == type_,
            *period_expense_filters(range_start, range_end),
        )
        .all()
    )
    totals: dict[uuid.UUID | Literal["shared"], dict[int, Decimal]] = {}
    for owner_id, cat_id, amount in rows:
        owner_key: uuid.UUID | Literal["shared"] = "shared" if owner_id is None else owner_id
        bucket = totals.setdefault(owner_key, {})
        bucket[cat_id] = bucket.get(cat_id, Decimal("0")) + (amount or Decimal("0"))
    return {
        owner_key: {cat_id: whole_won(total / months) for cat_id, total in cat_totals.items()}
        for owner_key, cat_totals in totals.items()
    }


def top_overspend_categories(
    current_breakdown: list[dict], avg_by_category: dict[int, Decimal], top_n: int = 1
) -> list[dict]:
    """이번 기간 카테고리별 지출을 최근 평균과 비교해, 평균보다 늘어난 카테고리를 증가폭이
    큰 순으로 top_n개 뽑는다 (대시보드 "여기서 줄이면 저축 여력이 생겨요" 하이라이트용)."""
    rows = []
    for row in current_breakdown:
        avg = avg_by_category.get(row["category_id"], Decimal("0"))
        delta = row["amount"] - avg
        if delta > 0 and row["amount"] > 0:  # 환불이 더 많은 카테고리는 줄일 지출이 아니다
            rows.append(
                {
                    "category_name": row["name"],
                    "amount": row["amount"],
                    "avg_amount": avg,
                    "delta": delta,
                }
            )
    rows.sort(key=lambda r: r["delta"], reverse=True)
    return rows[:top_n]


def owner_spending_detail(
    db: Session,
    date_from: date,
    date_to: date,
    owner_totals: list[dict],
    anchor_month_start: date,
) -> list[dict]:
    """totals_by_owner()가 반환한 owner_totals(배우자 각각 + 공통) 각각에 대해, 최근 3개월
    평균보다 지출이 늘어난 카테고리 하이라이트를 만든다 (대시보드 "부부별 지출 상세" 카드용).
    owner마다 반복 쿼리하지 않고 쿼리 2개(현재 기간 카테고리 breakdown, 최근 3개월 평균)로
    전체 owner를 배치 조회한다."""
    breakdown_by_owner = _category_breakdown_by_owner_batch(db, date_from, date_to, "expense")
    avg_by_owner = _trailing_average_by_owner_batch(db, anchor_month_start)
    highlight_out: list[dict] = []
    for owner in owner_totals:
        owner_key: uuid.UUID | Literal["shared"] = "shared" if owner["owner_user_id"] is None else owner["owner_user_id"]
        categories = breakdown_by_owner.get(owner_key, [])
        avg_by_category = avg_by_owner.get(owner_key, {})
        for highlight in top_overspend_categories(categories, avg_by_category, top_n=1):
            highlight_out.append(
                {"owner_user_id": owner["owner_user_id"], "display_name": owner["display_name"], **highlight}
            )
    return highlight_out



def last_recorded_on(db: Session) -> date | None:
    """누군가 손으로 적거나 CSV로 가져온 거래가 마지막으로 기록된 날(`created_at`, KST) — 홈 "며칠째 적은 내역이 없어요".
    반복거래 자동 생성은 사람이 적은 게 아니라 빼고, 거래 날짜가 아니라 기록한 날을 본다(어제 쓴 걸 오늘 적어도 오늘 적은 것)."""
    last = db.query(func.max(Transaction.created_at)).filter(Transaction.source.in_(("manual", "import"))).scalar()
    return last.date() if last is not None else None
