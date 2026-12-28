import logging
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session, joinedload, lazyload, selectinload

from app.constants.sort_order import DEFAULT_SORT_ORDER
from app.errors import ConflictError, InvalidInputError, NotFoundError
from app.models.account import Account
from app.models.category import Category
from app.models.combined_goal_member import CombinedGoalMember
from app.models.financial_goal import FinancialGoal
from app.models.goal_cap_category import GoalCapCategory
from app.models.goal_funding_source import GoalFundingSource
from app.models.goal_monthly_target import GoalMonthlyTarget
from app.models.loan import Loan
from app.models.savings_product import SavingsProduct
from app.services import combined_goal_service, goal_progress_service, growlio_client, plan_targets, real_estate_service
from app.utils.dates import now_kst, shift_month, year_month_str

logger = logging.getLogger(__name__)


class MonthlyTargetNotFoundError(NotFoundError):
    pass


class DuplicateFundingSourceProductError(ConflictError):
    pass


class FundingSourceNotFoundError(InvalidInputError):
    """자금원으로 지정한 상품·계좌·대출이 없다 — 그대로 넣으면 Postgres FK 위반(500)."""


class RealEstateFundingSourceError(InvalidInputError):
    """부동산 시세는 "모으는 돈"이 아니라 목표 진행으로 세지 않는다(growlio 목표 기준과 같음) — 부동산 상품과 그 짝
    담보대출은 자금원으로 연동하지 않는다."""


REAL_ESTATE_FUNDING_DETAIL = "부동산과 그 담보대출은 목표 자금으로 연동할 수 없어요."


class NetWorthGoalExistsError(ConflictError):
    """순자산 목표는 가구 전체 자산이 대상이라 둘 이상이면 진행률이 같은 값으로 겹친다 — 가구당 하나."""


class CombinedGoalExistsError(ConflictError):
    """부부 통합 목표는 "하나로 묶어 보는" 목표라 가구당 하나."""


# 자금원·월별 목표·수동 진행금액 대신 다른 원본(가구 순자산, 구성 합)을 쓰는 kind — 저장 시 그 값들을 버린다.
_DERIVED_KINDS = ("net_worth", combined_goal_service.KIND)


_MALFORMED_GROWLIO_DETAIL = "growlio 응답 형태가 예상과 다릅니다."


def _opt_float(raw: dict, key: str) -> float | None:
    value = raw.get(key)
    return None if value is None else float(value)


def _shape_or_502(shape, raw):
    """growlio 원본 dict를 응답 모델이 요구하는 칸으로 골라 형 변환한다 — 원본을 그대로 넘기면 형태가 다를 때 응답
    직렬화에서 500이 난다. 형태가 다르면 다른 growlio 실패처럼 502(GrowlioRequestError)."""
    try:
        return shape(raw)
    except (*growlio_client.MALFORMED_RESPONSE_ERRORS, AttributeError) as exc:  # AttributeError: dict가 아닌 응답
        raise growlio_client.GrowlioRequestError(_MALFORMED_GROWLIO_DETAIL) from exc


def _goal_settings_shape(raw: dict) -> dict:
    start = raw.get("goal_start_date")
    return {
        "is_configured": bool(raw["is_configured"]),
        "goal_amount": _opt_float(raw, "goal_amount"),
        "goal_annual_return_pct": _opt_float(raw, "goal_annual_return_pct"),
        "goal_start_date": None if start is None else date.fromisoformat(str(start)[:10]),
        "goal_initial_amount": _opt_float(raw, "goal_initial_amount"),
        "annual_deposit_goal": _opt_float(raw, "annual_deposit_goal"),
        "annual_dividend_goal": _opt_float(raw, "annual_dividend_goal"),
    }


_PERFORMANCE_KEYS = (
    "xirr_pct",
    "annual_return_pct",
    "cumulative_return_pct",
    "goal_annual_return_pct",
    "return_goal_gap_pct",
    "annual_deposit_goal",
    "annual_deposit_current",
    "deposit_achievement_pct",
)


def _performance_shape(raw: dict) -> dict:
    return {key: _opt_float(raw, key) for key in _PERFORMANCE_KEYS}


def _feasibility_shape(raw: dict) -> dict:
    note = raw.get("note")
    return {
        "required_return_pct": _opt_float(raw, "required_return_pct"),
        "pv": float(raw["pv"]),
        "n_months": int(raw["n_months"]),
        "note": None if note is None else str(note),
        "deposit_guide": [
            {
                "annual_return_pct": float(guide["annual_return_pct"]),
                "required_monthly_deposit": _opt_float(guide, "required_monthly_deposit"),
                "required_annual_deposit": _opt_float(guide, "required_annual_deposit"),
            }
            for guide in raw.get("deposit_guide") or []
        ],
    }


def fetch_growlio_goal_settings(bearer_token: str) -> dict:
    """재무목표 신규 작성 폼을 미리 채우기 위해 growlio 투자목표 설정값을 전달한다."""
    return _shape_or_502(_goal_settings_shape, growlio_client.fetch_investment_goal(bearer_token))


# 목표 → 자금원 → 상품 → (상품의) 자금원 → 목표, 목표 → 통합 구성 → 구성 목표로 관계가 되돌아와 같은 목표의 컬렉션(자금원·
# 월별 목표·통합 구성)을 경로마다 다시 읽었다(목표 목록 하나에 IN 쿼리 4개 더). 되돌아오는 쪽은 미리 읽지 않는다 — 구성 목표는
# 보통 같은 목록에 이미 읽혀 있어 그 컬렉션을 건드려도 쿼리가 없고, 상품의 연결 목표는 상품 목록 화면만 쓴다.
_GOAL_COLLECTIONS = (FinancialGoal.funding_sources, FinancialGoal.monthly_targets, FinancialGoal.combined_members)
LIST_GOAL_OPTIONS = (
    selectinload(FinancialGoal.funding_sources).options(
        # 자금원의 목표는 곧 이 목표 — 다대일이라 읽힌 목표를 쿼리 없이 찾는다.
        lazyload(GoalFundingSource.goal),
        joinedload(GoalFundingSource.savings_product).lazyload(SavingsProduct.goal_funding_source),
    ),
    selectinload(FinancialGoal.combined_members)
    .joinedload(CombinedGoalMember.member_goal)
    .options(*(lazyload(collection) for collection in _GOAL_COLLECTIONS)),
)


def list_goals(db: Session, *, include_archived: bool = False) -> list[FinancialGoal]:
    """목표 목록(우선순위순). 보관한 목표는 기본으로 뺀다 — 홈·코칭·저축 페이스·마일스톤 알림이 보관 목표를 다시
    집어 오지 않게. 목표 화면 목록(보관함 포함)만 `include_archived=True`."""
    query = db.query(FinancialGoal).options(*LIST_GOAL_OPTIONS)
    if not include_archived:
        query = query.filter(FinancialGoal.archived_at.is_(None))
    return query.order_by(FinancialGoal.priority, FinancialGoal.sort_order).all()


def active_cap_challenges(db: Session) -> list[FinancialGoal]:
    """진행 중(저장 상태 active·보관 안 함)인 지출 상한 챌린지 — 거래를 저장할 때마다 상한 알림이 보므로 목표 목록 전체를
    읽지 않는다(컬렉션은 관계 기본값 selectin — 챌린지 수와 무관한 IN 쿼리)."""
    return (
        db.query(FinancialGoal)
        .filter(
            FinancialGoal.kind == "challenge",
            FinancialGoal.challenge_metric == goal_progress_service.CATEGORY_CAP_METRIC,
            FinancialGoal.status == "active",
            FinancialGoal.archived_at.is_(None),
        )
        .all()
    )


def get_goal(db: Session, goal_id: int) -> FinancialGoal | None:
    return db.get(FinancialGoal, goal_id)


def _apply_funding_sources(db: Session, goal: FinancialGoal, funding_sources: list[dict] | None) -> None:
    existing_by_key = {
        (fs.savings_product_id, fs.account_id, fs.loan_id): fs for fs in goal.funding_sources
    }
    new_sources: list[GoalFundingSource] = []
    seen: set[tuple[str, int]] = set()
    mortgage_ids: set[int] | None = None
    for item in funding_sources or []:
        source_type, source_id = item["type"], item["id"]
        key = (source_type, source_id)
        if key in seen:
            continue
        seen.add(key)
        model = {"savings_product": SavingsProduct, "account": Account, "loan": Loan}.get(source_type)
        source = db.get(model, source_id) if model is not None else None
        if source is None:
            raise FundingSourceNotFoundError("자금원으로 지정한 항목을 찾을 수 없습니다.")
        existing_key = {
            "savings_product": (source_id, None, None),
            "account": (None, source_id, None),
            "loan": (None, None, source_id),
        }[source_type]
        if not source.is_active and existing_key not in existing_by_key:
            # 비활성 항목은 목표 금액에서 빠지므로(goal_progress_service.active_funding_sources) 새로 연결하지
            # 못하게 한다. 이미 연결된 행은 그대로 둬서 다시 활성화하면 되살아나게 한다.
            raise FundingSourceNotFoundError("비활성화한 항목은 자금원으로 연결할 수 없습니다.")
        if source_type == "savings_product":
            if source.product_type == "real_estate":
                raise RealEstateFundingSourceError(REAL_ESTATE_FUNDING_DETAIL)
            if existing_key not in existing_by_key:
                # 다른 목표가 이미 이 상품을 연동하고 있으면 잔액이 두 목표에 중복 집계되므로 막는다
                # (goal_funding_sources.savings_product_id unique 제약과 짝). 한 목표에 상품을
                # 여러 개 연동하는 것(부부가 각자 다른 상품으로 모으는 경우)은 계속 허용한다.
                conflict_query = db.query(GoalFundingSource).filter(
                    GoalFundingSource.savings_product_id == source_id
                )
                if goal.id is not None:
                    conflict_query = conflict_query.filter(GoalFundingSource.goal_id != goal.id)
                conflict = conflict_query.first()
                if conflict is not None:
                    raise DuplicateFundingSourceProductError(
                        f"'{conflict.savings_product.name}' 상품은 이미 다른 목표에 연동되어 있습니다."
                    )
            new_sources.append(existing_by_key.get(existing_key) or GoalFundingSource(savings_product_id=source_id))
        elif source_type == "account":
            new_sources.append(existing_by_key.get(existing_key) or GoalFundingSource(account_id=source_id))
        elif source_type == "loan":
            if mortgage_ids is None:
                mortgage_ids = real_estate_service.mortgage_loan_ids(db)
            if source_id in mortgage_ids:
                raise RealEstateFundingSourceError(REAL_ESTATE_FUNDING_DETAIL)
            new_sources.append(existing_by_key.get(existing_key) or GoalFundingSource(loan_id=source_id))
    goal.funding_sources = new_sources


def _apply_challenge_completion(
    db: Session, goal: FinancialGoal, now: datetime | None = None, current_amount: Decimal | None = None
) -> None:
    """kind="challenge"에서만 동작 — 진행금액(goal_progress_service.compute_current_amount,
    funding_sources 연동 시 연동 잔액 합, 미연동 시 manual_current_amount)이 목표금액에 도달하면
    succeeded로 전환하고 완료 시각을 기록한다(실제 축하 알림 발송 여부는 notification_service가
    별도로 판단한다). current_amount는 여러 챌린지를 한꺼번에 볼 때 미리 계산해 넘기는 값이다."""
    if goal.kind != "challenge":
        return
    now = now or now_kst()
    if current_amount is None:
        current_amount = goal_progress_service.compute_current_amount(db, goal, today=now.date())
    if goal.status == "active" and goal_progress_service.reached_target(goal, current_amount, now.date()):
        goal.status = "succeeded"
        goal.completed_at = now


def create_goal(
    db: Session,
    *,
    priority: int,
    name: str,
    target_age: int | None,
    required_amount: Decimal,
    monthly_saving_amount: Decimal,
    current_amount: Decimal = Decimal("0"),
    funding_sources: list[dict] | None = None,
    target_date: date | None = None,
    kind: str = "goal",
    description: str | None = None,
    start_date: date | None = None,
    created_by_id: uuid.UUID | None = None,
    monthly_targets: list[dict] | None = None,
    now: datetime | None = None,
    expected_annual_return_pct: Decimal | None = None,
    member_goal_ids: list[int] | None = None,
    growlio_user_ids: list[uuid.UUID] | None = None,
    exclude_real_estate: bool = False,
    challenge_metric: str = "amount",
    target_days: int | None = None,
    category_ids: list[int] | None = None,
) -> FinancialGoal:
    no_spend = challenge_metric == goal_progress_service.NO_SPEND_METRIC
    cap = challenge_metric == goal_progress_service.CATEGORY_CAP_METRIC
    if no_spend:
        if kind != "challenge":
            raise NoSpendChallengeError("무지출 날 수는 챌린지에만 정할 수 있어요.")
        _check_no_spend_period(start_date, target_date, target_days)
        # 금액 칸은 쓰지 않는다 — 진행값은 무지출 날 수(goal_progress_service.target_value)
        required_amount, current_amount, funding_sources, monthly_targets = Decimal("0"), Decimal("0"), None, None
    if cap:
        if kind != "challenge":
            raise CapChallengeError("지출 상한은 챌린지에만 정할 수 있어요.")
        _check_cap(start_date, target_date, required_amount)
        if target_date < (now or now_kst()).date():
            # 지난 기간으로 만들면 만들자마자 "성공"이 된다 — 상한 챌린지는 앞으로의 약속이다.
            raise CapChallengeError("종료일이 지난 지출 상한 챌린지는 만들 수 없어요.")
        category_ids = _cap_categories(db, category_ids, existing=set())
        # 진행값은 묶은 카테고리의 지출 합(goal_progress_service._cap_spent) — 자금원·월별 목표·직접 진행금액은 없다
        current_amount, funding_sources, monthly_targets = Decimal("0"), None, None
    elif category_ids:
        raise CapChallengeError("카테고리는 지출 상한 챌린지에만 정할 수 있어요.")
    if kind == "net_worth":
        if db.query(FinancialGoal.id).filter(FinancialGoal.kind == "net_worth").first() is not None:
            raise NetWorthGoalExistsError("순자산 목표는 하나만 만들 수 있어요. 기존 목표를 수정해 주세요.")
    if kind == combined_goal_service.KIND:
        if db.query(FinancialGoal.id).filter(FinancialGoal.kind == kind).first() is not None:
            raise CombinedGoalExistsError("통합 목표는 하나만 만들 수 있어요. 기존 목표를 수정해 주세요.")
    if kind in _DERIVED_KINDS:
        funding_sources, monthly_targets, current_amount = None, None, Decimal("0")
    goal = FinancialGoal(
        expected_annual_return_pct=expected_annual_return_pct,
        priority=priority,
        name=name,
        target_age=target_age,
        target_date=target_date,
        required_amount=required_amount,
        monthly_saving_amount=monthly_saving_amount,
        manual_current_amount=current_amount,
        sort_order=DEFAULT_SORT_ORDER,
        kind=kind,
        description=description,
        start_date=start_date,
        # 만든 사람은 챌린지에만 남긴다("누가 건 챌린지" 표시) — 장기·순자산·통합 목표는 부부 공동이다.
        created_by_id=created_by_id if kind == "challenge" else None,
        exclude_real_estate=exclude_real_estate and kind == "net_worth",
        challenge_metric=challenge_metric if no_spend or cap else "amount",
        target_days=target_days if no_spend else None,
    )
    _apply_funding_sources(db, goal, funding_sources)
    plan_targets.apply_monthly_targets(goal, monthly_targets, GoalMonthlyTarget)
    if kind == combined_goal_service.KIND:
        combined_goal_service.apply_members(db, goal, member_goal_ids or [], growlio_user_ids or [])
    db.add(goal)
    db.flush()  # 완료 판정(compute_current_amount)이 funding_sources 관계를 조회하려면 goal/fs가
    # 먼저 세션에 반영(pending -> flushed)되어 있어야 한다 — transient 상태에서는 관계 lazy-load가
    # 동작하지 않는다.
    if cap:
        _replace_cap_categories(db, goal.id, category_ids)
    _apply_challenge_completion(db, goal, now)
    if kind == combined_goal_service.KIND:
        combined_goal_service.recompute_required(db)
    db.commit()
    db.refresh(goal)
    return goal


def update_goal(
    db: Session,
    goal_id: int,
    priority: int,
    name: str,
    target_age: int | None,
    required_amount: Decimal,
    monthly_saving_amount: Decimal,
    current_amount: Decimal = Decimal("0"),
    funding_sources: list[dict] | None = None,
    target_date: date | None = None,
    description: str | None = None,
    start_date: date | None = None,
    monthly_targets: list[dict] | None = None,
    now: datetime | None = None,
    expected_annual_return_pct: Decimal | None = None,
    member_goal_ids: list[int] | None = None,
    growlio_user_ids: list[uuid.UUID] | None = None,
    exclude_real_estate: bool | None = None,
    target_days: int | None = None,
    category_ids: list[int] | None = None,
) -> FinancialGoal | None:
    """통합 목표의 구성은 member_goal_ids·growlio_user_ids가 둘 다 None이면 그대로 둔다. 어느 목표를 고쳐도 통합
    목표의 목표금액을 다시 맞춘다(구성 목표의 목표금액이 바뀔 수 있다). exclude_real_estate는 None이면 그대로(순자산 목표만)."""
    goal = db.get(FinancialGoal, goal_id)
    if goal is None:
        return None
    _ensure_not_archived(goal)
    if goal.kind in _DERIVED_KINDS:
        funding_sources, monthly_targets, current_amount = None, None, Decimal("0")
    if goal_progress_service.is_no_spend(goal):
        # 무지출 챌린지는 무지출로 남는다(종류는 바꾸지 않는다). target_days를 생략하면 그대로.
        target_days = goal.target_days if target_days is None else target_days
        _check_no_spend_period(start_date, target_date, target_days)
        goal.target_days = target_days
        required_amount, current_amount, funding_sources, monthly_targets = Decimal("0"), Decimal("0"), None, None
    cap = goal_progress_service.is_category_cap(goal)
    if cap:
        # 상한 챌린지는 상한 챌린지로 남는다. category_ids를 생략하면 묶은 카테고리를 그대로 둔다.
        _check_cap(start_date, target_date, required_amount)
        existing = goal_progress_service.cap_category_ids(db, [goal.id])[goal.id]
        if category_ids is not None:
            category_ids = _cap_categories(db, category_ids, existing=set(existing))
        current_amount, funding_sources, monthly_targets = Decimal("0"), None, None
    elif category_ids:
        raise CapChallengeError("카테고리는 지출 상한 챌린지에만 정할 수 있어요.")
    goal.priority = priority
    goal.name = name
    goal.target_age = target_age
    goal.target_date = target_date
    goal.required_amount = required_amount
    goal.monthly_saving_amount = monthly_saving_amount
    goal.expected_annual_return_pct = expected_annual_return_pct
    goal.manual_current_amount = current_amount
    goal.description = description
    goal.start_date = start_date
    if exclude_real_estate is not None and goal.kind == "net_worth":
        goal.exclude_real_estate = exclude_real_estate
    _apply_funding_sources(db, goal, funding_sources)
    plan_targets.apply_monthly_targets(goal, monthly_targets, GoalMonthlyTarget)
    if goal.kind == combined_goal_service.KIND and (member_goal_ids is not None or growlio_user_ids is not None):
        combined_goal_service.apply_members(db, goal, member_goal_ids or [], growlio_user_ids or [])
    if cap and category_ids is not None:
        _replace_cap_categories(db, goal.id, category_ids)
    db.flush()
    _apply_challenge_completion(db, goal, now)
    combined_goal_service.recompute_required(db)
    db.commit()
    db.refresh(goal)
    return goal


ARCHIVABLE_KINDS = ("goal", "challenge")


class NoSpendChallengeError(InvalidInputError):
    pass


def _check_no_spend_period(start_date: date | None, target_date: date | None, target_days: int | None) -> None:
    """무지출 챌린지는 기간과 목표 날 수가 있어야 하고, 날 수가 기간보다 길 수 없다."""
    if start_date is None or target_date is None:
        raise NoSpendChallengeError("무지출 챌린지는 시작일과 종료일을 정해 주세요.")
    if target_days is None:
        raise NoSpendChallengeError("무지출 챌린지는 목표 날 수를 정해 주세요.")
    period = (target_date - start_date).days + 1
    if target_days > period:
        raise NoSpendChallengeError(f"목표 날 수는 챌린지 기간({period}일)보다 길 수 없어요.")


class CapChallengeError(InvalidInputError):
    pass


# 상한 챌린지 하나에 묶을 수 있는 카테고리 수(스키마 max_length와 같다)
MAX_CAP_CATEGORIES = 20


def _check_cap(start_date: date | None, target_date: date | None, cap_amount: Decimal) -> None:
    """상한 챌린지는 기간과 0원보다 큰 상한이 있어야 한다."""
    if start_date is None or target_date is None:
        raise CapChallengeError("지출 상한 챌린지는 시작일과 종료일을 정해 주세요.")
    if cap_amount <= 0:
        raise CapChallengeError("지출 상한은 0원보다 크게 정해 주세요.")


def _cap_categories(db: Session, category_ids: list[int] | None, *, existing: set[int]) -> list[int]:
    """묶을 카테고리 검사 — 하나 이상, 지출 카테고리(저축 아님)만. 이미 묶인 카테고리는 그 사이 비활성화했어도 그대로
    둘 수 있고, 새로 묶는 것은 활성 카테고리만. 중복은 한 번으로."""
    ids = list(dict.fromkeys(category_ids or []))
    if not ids:
        raise CapChallengeError("지출 상한 챌린지는 카테고리를 하나 이상 골라 주세요.")
    if len(ids) > MAX_CAP_CATEGORIES:
        raise CapChallengeError(f"카테고리는 {MAX_CAP_CATEGORIES}개까지 고를 수 있어요.")
    found = {c.id: c for c in db.query(Category).filter(Category.id.in_(ids))}
    for category_id in ids:
        category = found.get(category_id)
        if category is None:
            raise CapChallengeError("고른 카테고리를 찾을 수 없어요.")
        if category.kind != "expense" or category.is_savings:
            raise CapChallengeError(f"'{category.name}'은(는) 지출 카테고리가 아니라 상한을 정할 수 없어요.")
        if not category.is_active and category_id not in existing:
            raise CapChallengeError(f"'{category.name}'은(는) 쓰지 않는 카테고리라 고를 수 없어요.")
    return ids


def _replace_cap_categories(db: Session, goal_id: int, category_ids: list[int]) -> None:
    db.query(GoalCapCategory).filter(GoalCapCategory.goal_id == goal_id).delete(synchronize_session=False)
    db.add_all(GoalCapCategory(goal_id=goal_id, category_id=category_id) for category_id in category_ids)


class GoalNotArchivableError(ConflictError):
    pass


class GoalArchivedError(ConflictError):
    pass


def _ensure_not_archived(goal: FinancialGoal) -> None:
    """보관한 목표는 고치지 않는다 — 얼린 진행금액이 덮이고, 풀어 둔 상품을 다시 연결하면 그 상품을 진행 중인
    목표에 쓸 수 없게 된다(상품 하나는 목표 하나에만). 고치려면 먼저 해제한다."""
    if goal.archived_at is not None:
        raise GoalArchivedError("보관한 목표는 수정할 수 없어요. 보관을 해제한 뒤 고쳐 주세요.")


def record_achievement(goal: FinancialGoal, current_amount: Decimal, today: date) -> bool:
    """진행금액이 목표금액에 처음 닿았으면 achieved_on을 채운다(커밋은 호출자). 이미 채웠거나 보관했거나 목표금액이
    없으면 그대로. 진행금액이 다시 내려가도 지우지 않는다 — 언제 이뤘는지는 기록이다. 바뀌었으면 True."""
    if goal.achieved_on is not None or goal.archived_at is not None:
        return False
    if not goal_progress_service.reached_target(goal, current_amount, today):
        return False
    goal.achieved_on = today
    return True


def archive_goal(db: Session, goal_id: int, *, release_funding: bool, now: datetime) -> FinancialGoal | None:
    """목표 보관(장기 목표·챌린지만 — 순자산·통합 목표는 가구에 하나뿐인 기준 목표라 보관하지 않는다, 409).
    진행금액은 **항상** 지금 값으로 얼린다(manual_current_amount — goal_progress_service.current_amount_from_breakdown이
    보관+미연동이면 이 값을 쓴다; 자금원 없이 월별 달성액으로 세던 목표도 보관 뒤 0으로 보이지 않게).
    `release_funding`이면 자금원 연결을 풀어 그 상품을 다음 목표에 연결할 수 있게 한다. 통합 목표 구성에서도 뺀다 —
    남겨 두면 연결을 푼 상품 잔액이 growlio 합산과 겹침 차감 없이 이중으로 잡히고 목표금액에도 남는다(해제해도
    되살리지 않는다). 이미 보관된 목표는 그대로 돌려준다(멱등). 없으면 None."""
    goal = db.get(FinancialGoal, goal_id)
    if goal is None:
        return None
    if goal.kind not in ARCHIVABLE_KINDS:
        raise GoalNotArchivableError("순자산·통합 목표는 보관할 수 없어요. 목표 금액을 올려 이어가 보세요.")
    if goal.archived_at is not None:
        return goal
    goal.manual_current_amount = goal_progress_service.compute_current_amount(db, goal, today=now.date())
    if release_funding:
        goal.funding_sources.clear()
    goal.archived_at = now
    combined_goal_service.detach_member_goal(db, goal.id)
    combined_goal_service.recompute_required(db)
    db.commit()
    db.refresh(goal)
    return goal


def unarchive_goal(db: Session, goal_id: int) -> FinancialGoal | None:
    """보관 해제 — 풀어 둔 자금원 연결은 되살리지 않는다(그 사이 다른 목표에 연결했을 수 있다). 진행금액은 보관 때
    얼린 값을 이어간다: 자금원 없이 월별 목표가 있는 장기 목표는 해제 뒤 진행금액이 월별 달성액 합이므로
    (`goal_progress_service.current_amount_from_breakdown`), 연결을 풀고 보관했던 목표는 그 합이 0 근처라 진행금액이
    사라진다 — 얼린 값과의 차이를 마지막 달 달성액에 더해 맞춘다(음수가 되면 0). 없으면 None."""
    goal = db.get(FinancialGoal, goal_id)
    if goal is None:
        return None
    if goal.archived_at is not None and goal.kind == "goal" and not goal.funding_sources and goal.monthly_targets:
        diff = goal.manual_current_amount - sum((mt.achieved_amount for mt in goal.monthly_targets), Decimal("0"))
        if diff:
            last = max(goal.monthly_targets, key=lambda mt: mt.year_month)
            last.achieved_amount = max(last.achieved_amount + diff, Decimal("0"))
    goal.archived_at = None
    db.commit()
    db.refresh(goal)
    return goal


def delete_goal(db: Session, goal_id: int) -> bool:
    """대상 목표가 있으면 삭제하고 True, 없으면 False (라우터가 404로 변환)."""
    goal = db.get(FinancialGoal, goal_id)
    if goal is None:
        return False
    combined_goal_service.detach_member_goal(db, goal.id)
    db.delete(goal)
    db.flush()
    combined_goal_service.recompute_required(db)
    db.commit()
    return True


def update_monthly_target_achieved(
    db: Session, goal_id: int, year_month: str, achieved_amount: Decimal
) -> FinancialGoal | None:
    """kind="goal"의 미연동 월별계획 카드에서 특정 달의 달성 금액만 가볍게 갱신한다 (챌린지의
    "진행 금액 갱신"과 동등한 부분 업데이트 — 전체 목표/월별 계획을 다시 보내지 않아도 됨)."""
    goal = db.get(FinancialGoal, goal_id)
    if goal is None:
        return None
    _ensure_not_archived(goal)
    target = next((mt for mt in goal.monthly_targets if mt.year_month == year_month), None)
    if target is None:
        raise MonthlyTargetNotFoundError(f"{year_month}에 해당하는 월별 목표를 찾을 수 없습니다.")
    target.achieved_amount = achieved_amount
    db.commit()
    db.refresh(goal)
    return goal


def sync_challenge_statuses(db: Session, now: datetime) -> list[FinancialGoal]:
    """매일 안전망(app/scheduler/jobs.py::daily_threshold_safety_net) 전용 — 목표를 수정하지
    않아도 연동 잔액(저축상품 이자, 계좌 입금 등)이 자연히 늘어 목표액을 넘긴 challenge를
    succeeded로 전환한다. 저장 이벤트가 없으면 _apply_challenge_completion이 호출될 기회 자체가
    없다는 문제의 보완책. active 상태인 challenge만 재검사한다."""
    transitioned: list[FinancialGoal] = []
    challenges = (
        db.query(FinancialGoal)
        .filter(
            FinancialGoal.kind == "challenge", FinancialGoal.status == "active", FinancialGoal.archived_at.is_(None)
        )
        .all()
    )
    # 챌린지마다 compute_current_amount를 돌리면 N+1 — 목표 목록과 같은 일괄 계산을 쓴다.
    amounts = goal_progress_service.current_amounts(db, challenges, today=now.date())
    for goal in challenges:
        _apply_challenge_completion(db, goal, now, amounts[goal.id])
        if goal.status == "succeeded":
            transitioned.append(goal)
    if transitioned:
        db.commit()
    return transitioned


DIRECT_DEPOSIT_MONTHS = 6


def _linked_growlio_account_ids(goal: FinancialGoal) -> list[str]:
    return [
        fs.savings_product.growlio_account_id
        for fs in goal_progress_service.active_funding_sources(goal)
        if fs.savings_product is not None and fs.savings_product.growlio_account_id
    ]


def _linked_growlio_extras(goal: FinancialGoal, out: dict, bearer_token: str, today: date) -> dict:
    """연동된 growlio 계좌만의 실제 수익률·그 수익률 기준 예상 달성월·growlio 직접 입금(최근 6개월). 각 호출은
    best-effort다 — growlio가 이 엔드포인트를 모르는 구버전이거나 실패하거나 응답 형태가 다르면 해당 필드만 비운다
    (카드의 나머지는 유지)."""
    account_ids = _linked_growlio_account_ids(goal)
    extras: dict = {"linked_performance": None, "eta_with_actual_return_year_month": None, "direct_deposits": []}
    if not account_ids:
        return extras
    try:
        raw = growlio_client.fetch_account_performance(bearer_token, account_ids)
        # 응답 모델(GrowlioAccountPerformanceOut)이 요구하는 칸을 여기서 확인한다 — 원본 dict를 그대로 넘기면
        # 형태가 다를 때 응답 직렬화에서 500이 난다(이 try가 못 잡는 곳).
        xirr = raw.get("xirr_pct")
        perf = {
            "xirr_pct": None if xirr is None else float(xirr),
            "current_value_krw": float(raw["current_value_krw"]),
            "net_invested_krw": float(raw["net_invested_krw"]),
            "account_count": int(raw["account_count"]),
        }
        eta = None
        if perf["xirr_pct"] is not None:
            eta = goal_progress_service.compute_eta_with_return(
                today,
                out["current_amount"],
                goal.required_amount,
                out["planned_monthly_amount"],
                Decimal(str(perf["xirr_pct"])),
            )
        extras["linked_performance"], extras["eta_with_actual_return_year_month"] = perf, eta
    except (growlio_client.GrowlioRequestError, *growlio_client.MALFORMED_RESPONSE_ERRORS):
        logger.info("growlio_account_performance_unavailable goal_id=%s", goal.id, exc_info=True)
    try:
        start_month = year_month_str(shift_month(today, -(DIRECT_DEPOSIT_MONTHS - 1)))
        by_month: dict[str, Decimal] = {}
        for row in growlio_client.fetch_net_deposits(bearer_token, account_ids, start_month):
            by_month[row["month"]] = by_month.get(row["month"], Decimal("0")) + growlio_client.to_decimal_krw(
                row["net_deposit_krw"]
            )
        extras["direct_deposits"] = [
            {"month": month, "amount": amount} for month, amount in sorted(by_month.items()) if amount
        ]
    except (growlio_client.GrowlioRequestError, *growlio_client.MALFORMED_RESPONSE_ERRORS):
        logger.info("growlio_net_deposits_unavailable goal_id=%s", goal.id, exc_info=True)
    return extras


def fetch_growlio_insight(db: Session, goal: FinancialGoal, bearer_token: str, today: date) -> dict:
    """목표 상세의 "투자 수익을 반영하면?" 카드 — growlio 실적 수익률(performance)과 이 목표의 달성 가능성
    (feasibility: 현재 금액·목표 금액·남은 개월·월 계획으로 필요 연수익률과 프리셋별 필요 적립액)을 묶는다.
    목표일이 없으면 기간을 알 수 없어 feasibility는 None. growlio 미설정/실패는 전역 핸들러가 501/502로 바꾼다."""
    out = goal_progress_service.to_out(db, goal, today)
    performance = _shape_or_502(_performance_shape, growlio_client.fetch_performance(bearer_token))
    feasibility = None
    if out["months_remaining"]:
        raw_feasibility = growlio_client.fetch_goal_feasibility(
            bearer_token,
            goal.required_amount,
            out["current_amount"],
            out["months_remaining"],
            out["planned_monthly_amount"],
        )
        feasibility = _shape_or_502(_feasibility_shape, raw_feasibility)
    return {"performance": performance, "feasibility": feasibility, **_linked_growlio_extras(goal, out, bearer_token, today)}
