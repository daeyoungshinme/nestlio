import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.constants.sections import EXPENSE_SECTIONS, SECTIONS
from app.errors import ConflictError, InvalidInputError
from app.models.annual_plan_item import AnnualPlanItem
from app.models.annual_plan_item_monthly_target import AnnualPlanItemMonthlyTarget
from app.models.category import Category
from app.services import (
    budget_service,
    coaching_settings_service,
    irregular_spending_service,
    plan_targets,
    recurring_service,
    request_cache,
    transaction_report_service,
    transaction_trend_service,
    user_service,
)
from app.utils.dates import (
    parse_year_month,
    recent_month_starts,
    span_bounds,
    year_bounds,
    year_month_of,
    year_month_str,
)
from app.utils.money import monthly_equivalent, whole_won
from app.utils.plan_status import pct_of


def list_items(db: Session, year: int, section: str | None = None) -> list[AnnualPlanItem]:
    query = (
        db.query(AnnualPlanItem)
        .options(selectinload(AnnualPlanItem.monthly_targets))
        .filter(AnnualPlanItem.year == year)
    )
    if section is not None:
        query = query.filter(AnnualPlanItem.section == section)
    return query.order_by(AnnualPlanItem.section, AnnualPlanItem.sort_order).all()


@request_cache.memoized
def monthly_targets_for_month(db: Session, year_month: str) -> list[tuple[AnnualPlanItem, Decimal]]:
    """그 달에 값이 설정된 모든 AnnualPlanItem과 해당 월의 **실제 계획 금액**(반복거래 연동 시 그 금액)
    쌍을 (section, sort_order) 순으로 반환한다 — 이번 달 계획 화면(cashflow_plan_service.list_items)의 소스."""
    year = int(year_month[:4])
    rows = (
        db.query(AnnualPlanItem, AnnualPlanItemMonthlyTarget.target_amount)
        .join(AnnualPlanItemMonthlyTarget, AnnualPlanItemMonthlyTarget.item_id == AnnualPlanItem.id)
        # 호출자(_month_view의 spans_multiple_months, copy_from_previous_month)가 항목마다 monthly_targets를
        # 읽으므로 미리 한 번에 싣는다 — 안 하면 항목 수만큼 SELECT가 더 나간다(N+1).
        .options(selectinload(AnnualPlanItem.monthly_targets))
        .filter(AnnualPlanItem.year == year, AnnualPlanItemMonthlyTarget.year_month == year_month)
        .order_by(AnnualPlanItem.section, AnnualPlanItem.sort_order, AnnualPlanItem.id)
        .all()
    )
    return [(item, item.amount_for(target)) for item, target in rows]


def set_month_target(item: AnnualPlanItem, year_month: str, amount: Decimal) -> None:
    """항목의 한 달 target만 바꾸거나 새로 만든다(나머지 달은 그대로). 적용 기간(start/end_month)
    밖의 달이면 기간을 그 달까지 넓힌다 — 이번 달 계획 화면에서 연간 항목의 한 달만 조정하는 경로."""
    for mt in item.monthly_targets:
        if mt.year_month == year_month:
            mt.target_amount = amount
            break
    else:
        item.monthly_targets.append(AnnualPlanItemMonthlyTarget(year_month=year_month, target_amount=amount))
    item.start_month = min(item.start_month, year_month)
    item.end_month = max(item.end_month, year_month)


class InvalidPlanReferenceError(InvalidInputError):
    """계획 항목의 카테고리가 없거나(FK 위반 → 500) 섹션과 구분이 다름(수입 섹션에 지출 카테고리 등)."""


def validate_item_references(
    db: Session,
    section: str,
    category_id: int | None,
    owner_user_id: uuid.UUID | None,
    current: AnnualPlanItem | None = None,
) -> None:
    """계획 항목 저장 전 참조 검사 — 이번 달·연간·할부 저장이 공유한다. 기존 항목에서 그대로 돌아오는 값은 통과."""
    user_service.validate_owner(db, owner_user_id, current=current.owner_user_id if current else None)
    if category_id is None:
        return
    if current is not None and current.category_id == category_id and current.section == section:
        return
    category = db.get(Category, category_id)
    if category is None:
        raise InvalidPlanReferenceError("카테고리를 찾을 수 없습니다.")
    if (category.kind == "income") != (section == "income"):
        raise InvalidPlanReferenceError("수입 항목에는 수입 카테고리, 지출 항목에는 지출 카테고리만 쓸 수 있습니다.")
    if category.is_savings:
        # 저축 카테고리 거래는 지출 실적(period_expense_filters)에서 빠지므로 이 항목의 실적은 영원히 0이 되고,
        # 저축·투자 상품 계획과 이중으로 잡힌다. seed_year도 같은 이유로 저축 카테고리를 뺀다.
        raise InvalidPlanReferenceError("저축 카테고리는 저축·투자 상품 계획에서 관리합니다.")


def upsert_item(
    db: Session,
    id: int | None,
    year: int,
    section: str,
    owner_user_id: uuid.UUID | None,
    name: str,
    category_id: int | None,
    sort_order: int,
    updated_by: uuid.UUID,
    start_month: str,
    end_month: str,
    monthly_targets: list[dict] | None = None,
) -> AnnualPlanItem | None:
    """id가 없으면 새 항목을 만들고, 있으면 그 항목을 고친다. 없는 id면 None(라우터가 404) — 조용히 새 항목을
    만들면 이미 지워진 항목을 다른 탭에서 저장할 때 중복 항목이 생긴다(cashflow_plan_service.upsert_item과 같은 규칙)."""
    if id is None:
        validate_item_references(db, section, category_id, owner_user_id)
        item = AnnualPlanItem(year=year, section=section)
        db.add(item)
    else:
        item = db.get(AnnualPlanItem, id)
        if item is None:
            return None
        validate_item_references(db, section, category_id, owner_user_id, current=item)
        item.year = year
        item.section = section
    item.owner_user_id = owner_user_id
    item.name = name
    item.category_id = category_id
    item.sort_order = sort_order
    item.updated_by = updated_by
    item.start_month = start_month
    item.end_month = end_month
    plan_targets.apply_monthly_targets(item, monthly_targets, AnnualPlanItemMonthlyTarget)
    db.commit()
    db.refresh(item)
    return item


def irregular_items_in_month(items: list[AnnualPlanItem], year_month: str, category_id: int | None) -> list[AnnualPlanItem]:
    """그 달에 이 카테고리로 금액을 잡아 둔 비정기 항목들."""
    return [
        item
        for item in items
        if item.section == "irregular"
        and item.effective_category_id == category_id
        and any(t.year_month == year_month and t.target_amount > 0 for t in item.monthly_targets)
    ]


def add_irregular_month(
    db: Session, year_month: str, category_id: int, amount: Decimal, updated_by: uuid.UUID
) -> AnnualPlanItem:
    """"다가오는 큰 지출"에서 바로 넣기 — 이 카테고리의 공동 비정기 항목이 있으면 그 달 금액만 더하고, 없으면 만든다.
    그해 계획이 비어 있으면 거절한다: 항목이 하나라도 생기면 새해 계획 마법사(`seed_year`)를 쓸 수 없게 된다."""
    year = int(year_month[:4])
    items = list_items(db, year)
    if not items:
        raise ConflictError(f"{year}년 계획이 아직 비어 있어요. 새해 계획부터 시작해 주세요.")
    if irregular_items_in_month(items, year_month, category_id):
        raise ConflictError("그 달 계획에 이미 들어 있어요.")
    category = db.get(Category, category_id)
    if category is None:
        raise InvalidPlanReferenceError("카테고리를 찾을 수 없습니다.")
    irregular = [item for item in items if item.section == "irregular"]
    target = {"year_month": year_month, "target_amount": amount}
    for item in irregular:
        if (
            item.category_id == category_id
            and item.owner_user_id is None
            and item.recurring_expense_id is None
            and item.installment_total is None
        ):
            months = {t.year_month: t.target_amount for t in item.monthly_targets} | {year_month: amount}
            return upsert_item(
                db, item.id, year, item.section, None, item.name, category_id, item.sort_order, updated_by,
                min(item.start_month, year_month), max(item.end_month, year_month),
                [{"year_month": m, "target_amount": a} for m, a in sorted(months.items())],
            )  # fmt: skip
    sort_order = max((item.sort_order for item in irregular), default=-1) + 1
    return upsert_item(
        db, None, year, "irregular", None, category.name, category_id, sort_order, updated_by, year_month, year_month, [target]
    )


def delete_item(db: Session, id: int) -> bool:
    """대상 항목이 있으면 삭제하고 True, 없으면 False (라우터가 404로 변환)."""
    item = db.get(AnnualPlanItem, id)
    if item is None:
        return False
    db.delete(item)
    db.commit()
    return True


def item_to_out(item: AnnualPlanItem) -> dict:
    category = item.effective_category
    return {
        "id": item.id,
        "year": item.year,
        "section": item.section,
        "owner_user_id": item.owner_user_id,
        "name": item.name,
        "category_id": item.effective_category_id,
        "category_name": category.name if category else None,
        "category_color": category.color if category else None,
        "sort_order": item.sort_order,
        "updated_at": item.updated_at,
        "start_month": item.start_month,
        "end_month": item.end_month,
        "installment_total": item.installment_total,
        "installment_total_amount": item.installment_total_amount,
        "recurring_expense_id": item.recurring_expense_id,
        "recurring_active": item.recurring_active,
        "annual_target": sum((item.amount_for(mt.target_amount) for mt in item.monthly_targets), Decimal("0")),
        "monthly_targets": [
            {"year_month": mt.year_month, "target_amount": item.amount_for(mt.target_amount)}
            for mt in item.monthly_targets
        ],
    }


def _section_monthly_targets(db: Session, year: int, section: str) -> dict[str, Decimal]:
    """그 섹션에 속한 모든 항목의 월별 목표금액을 월별로 합산한다 — 섹션 총액은 저장하지 않고
    항목 합으로 파생시킨다(이번 달 계획 compute_summary와 동일 원칙). 반복거래 연동 금액을 반영한다."""
    query = (
        db.query(AnnualPlanItemMonthlyTarget.year_month, func.sum(plan_targets.EFFECTIVE_TARGET_AMOUNT))
        .select_from(AnnualPlanItemMonthlyTarget)
        .join(AnnualPlanItem, AnnualPlanItemMonthlyTarget.item_id == AnnualPlanItem.id)
    )
    rows = (
        plan_targets.join_recurring(query)
        .filter(AnnualPlanItem.year == year, AnnualPlanItem.section == section)
        .group_by(AnnualPlanItemMonthlyTarget.year_month)
        .all()
    )
    return {year_month: amount or Decimal("0") for year_month, amount in rows}


def section_summary(
    db: Session,
    year: int,
    section: str,
    today: date,
    breakdown: list[dict],
    warn_pct: float | None = None,
    critical_pct: float | None = None,
) -> dict:
    elapsed_months = plan_targets.elapsed_months(year, today)
    targets_by_month = _section_monthly_targets(db, year, section)

    monthly_out = []
    actual_total = Decimal("0")
    target_to_date = Decimal("0")
    for i, month in enumerate(range(1, 13)):
        year_month = year_month_of(year, month)
        target = targets_by_month.get(year_month, Decimal("0.00"))
        actual = breakdown[i][section] if i < elapsed_months else None
        pct = pct_of(actual, target, zero_planned_default=None) if actual is not None else None
        monthly_out.append(
            {
                "year_month": year_month,
                "target_amount": target,
                "actual": actual,
                "pct": pct,
                "status": plan_targets.budget_status(section, pct, warn_pct, critical_pct)
                if pct is not None
                else None,
            }
        )
        if actual is not None:
            actual_total += actual
            target_to_date += target

    annual_target = sum(targets_by_month.values(), Decimal("0"))
    pct = pct_of(actual_total, target_to_date, zero_planned_default=None)
    annual_pct = pct_of(actual_total, annual_target, zero_planned_default=None)
    return {
        "section": section,
        "elapsed_months": elapsed_months,
        "annual_target": annual_target,
        "target_to_date": target_to_date,
        "actual": actual_total,
        "pct": pct,
        "annual_pct": annual_pct,
        "status": plan_targets.budget_status(section, pct, warn_pct, critical_pct) if pct is not None else None,
        "monthly": monthly_out,
    }


def summary_for_year(
    db: Session, year: int, today: date, warn_pct: float | None = None, critical_pct: float | None = None
) -> dict:
    breakdown = transaction_trend_service.yearly_monthly_breakdown(db, year)
    sections = {
        section: section_summary(db, year, section, today, breakdown, warn_pct, critical_pct)
        for section in SECTIONS
    }
    expense_total = sum(
        (sections[section]["annual_target"] for section in EXPENSE_SECTIONS), Decimal("0")
    )
    available = sections["income"]["annual_target"] - expense_total
    return {**sections, "expense_total": expense_total, "available": available}


def progress_to_date(db: Session, until: date) -> dict | None:
    """`until`이 속한 해의 1월 ~ `until`이 속한 달까지 누적 계획 대비 실적 — 월간 메일 "올해 계획 대비" 한 줄. 계획 › 연간
    머리글과 같은 계산(`summary_for_year`의 `target_to_date`·`actual`)이고, 지출은 고정·변동·비정기 합. 그해 계획이
    없거나 그때까지 계획한 수입·지출이 모두 0이면 None."""
    year = until.year
    if not list_items(db, year):
        return None
    summary = summary_for_year(db, year, until)
    income = {"planned": summary["income"]["target_to_date"], "actual": summary["income"]["actual"]}
    expense = {
        "planned": sum((summary[s]["target_to_date"] for s in EXPENSE_SECTIONS), Decimal("0")),
        "actual": sum((summary[s]["actual"] for s in EXPENSE_SECTIONS), Decimal("0")),
    }
    if income["planned"] <= 0 and expense["planned"] <= 0:
        return None
    return {"year": year, "through_month": until.month, "income": income, "expense": expense}


def category_budgets_for_year(db: Session, year: int) -> dict[int, Decimal]:
    """카테고리가 있는 항목들의 12개월 목표금액을 카테고리별로 합산한다 —
    budget_service.get_budgets_for_month의 연간 버전(반복거래 연동 금액/카테고리 반영)."""
    query = (
        db.query(plan_targets.EFFECTIVE_CATEGORY_ID, func.sum(plan_targets.EFFECTIVE_TARGET_AMOUNT))
        .select_from(AnnualPlanItemMonthlyTarget)
        .join(AnnualPlanItem, AnnualPlanItemMonthlyTarget.item_id == AnnualPlanItem.id)
    )
    rows = (
        plan_targets.join_recurring(query)
        .filter(AnnualPlanItem.year == year, plan_targets.EFFECTIVE_CATEGORY_ID.isnot(None))
        .group_by(plan_targets.EFFECTIVE_CATEGORY_ID)
        .all()
    )
    return dict(rows)


def category_budget_vs_actual(
    db: Session, year: int, warn_pct: float | None = None, critical_pct: float | None = None
) -> list[dict]:
    """budget_service.budget_vs_actual의 연간 버전 — 카테고리별 연간 목표금액 대비 그 해 전체
    실제 지출을 비교한다. 추세 제안값(suggested_amount)은 연 단위에서 의미가 없어 생략한다.
    행 골격·status 임계값은 budget_service.build_category_rows로 월간과 통일한다."""
    start, end = year_bounds(year)
    actuals = {
        row["category_id"]: row["amount"]
        for row in transaction_report_service.category_breakdown(db, start, end, "expense")
    }
    budgets = category_budgets_for_year(db, year)
    return budget_service.build_category_rows(db, actuals, budgets, warn_pct, critical_pct)


def plan_year_to_start(db: Session, today: date) -> int | None:
    """새해 계획 철(12월 → 이듬해, 1월 → 올해)에 그해 연간계획이 아직 비어 있으면 그 해, 아니면 None — 홈의 "계획 세우기"
    줄(`GET /dashboard`)과 1월 결산 메일이 새해 마법사로 안내한다. 한 항목이라도 있으면 이미 시작한 것으로 본다."""
    if today.month == 12:
        year = today.year + 1
    elif today.month == 1:
        year = today.year
    else:
        return None
    started = db.query(AnnualPlanItem.id).filter(AnnualPlanItem.year == year).first() is not None
    return None if started else year


SEED_SOURCES = ("previous_year", "recurring", "recent_average", "recent_year_average")


class PlanAlreadyExistsError(ConflictError):
    pass


def _seed_item(year: int, section: str, name: str, category_id: int | None, sort_order: int, updated_by: uuid.UUID,
               monthly: dict[str, Decimal], **extra) -> AnnualPlanItem:
    months = sorted(monthly)
    return AnnualPlanItem(
        year=year,
        section=section,
        name=name,
        category_id=category_id,
        sort_order=sort_order,
        start_month=months[0],
        end_month=months[-1],
        updated_by=updated_by,
        monthly_targets=[AnnualPlanItemMonthlyTarget(year_month=ym, target_amount=amt) for ym, amt in monthly.items()],
        **extra,
    )


def copyable_owner(db: Session, owner_user_id: uuid.UUID | None) -> uuid.UUID | None:
    """복사로 새로 만드는 항목의 소유자 — 그새 제거된 배우자면 비운다(저장 경로 `validate_owner`는 제거된 사람을 새로
    지정하지 못하게 막는다; 새해 마법사·1월로 넘기는 지난달 복사가 같은 기준)."""
    if owner_user_id is None or user_service.get_active_user(db, owner_user_id) is None:
        return None
    return owner_user_id


def _section_for(category) -> str:
    return "income" if category.kind == "income" else category.type


def in_recurring_period(recurring, ym: str) -> bool:
    """그 달이 반복거래의 시작일~종료일 안인지(월 단위) — 새해 마법사와 지난달 복사가 연동 항목을 그 달로 옮길지 정한다."""
    first = year_month_str(recurring.start_date) if recurring.start_date else None
    last = year_month_str(recurring.end_date) if recurring.end_date else None
    return (first is None or ym >= first) and (last is None or ym <= last)


def _recurring_monthly_amounts(recurring, year: int) -> tuple[dict[str, Decimal], bool]:
    """반복거래 하나를 그 해 월별 계획 금액으로 바꾼다. (월별 금액, 연동 가능 여부) — 매달 한 번 나가는
    항목만 반복거래 연동(read-through)이 월 금액과 같아 연동하고, 한 달에 여러 번/매주/매년은 금액만 채운다.
    시작일 전·종료일 뒤 달은 채우지 않는다(2027-03에 끝나는 할부금이 2027년 내내 잡히지 않게)."""
    months = [ym for ym in (year_month_of(year, m) for m in range(1, 13)) if in_recurring_period(recurring, ym)]
    if recurring.frequency == "yearly":
        due = recurring.next_due_date or recurring.start_date
        ym = year_month_of(year, due.month)
        return ({ym: recurring.amount} if ym in months else {}), False
    if recurring.frequency == "weekly":
        monthly = monthly_equivalent(recurring.amount, "weekly")
        return dict.fromkeys(months, monthly), False
    times = len(recurring.days_of_month or []) or 1
    return dict.fromkeys(months, recurring.amount * times), times == 1


def _seed_candidates(
    db: Session, year: int, source: str, updated_by: uuid.UUID, today: date
) -> list[tuple[str, AnnualPlanItem]]:
    """새해 마법사가 만들 항목들 — (고르기 키, 저장 전 항목). 미리보기(`seed_preview`)와 저장(`seed_year`)이 같은
    목록을 쓴다. 키는 출처 안에서 고유하다(작년 항목 `plan:<id>`, 반복거래 `recurring:<id>`, 평균 `category:<id>`).
      - previous_year: 작년 항목을 월만 올해로 옮겨 그대로 복사(반복거래 연동 포함). 할부 항목은 뺀다 — 할부는
        한 해 안에서 끝나므로(split_item_into_months) 올해로 옮기면 끝난 할부가 "1/4"부터 다시 생긴다. 연동된
        반복거래가 꺼졌으면 빼고, 그 기간(시작일~종료일) 밖 달은 채우지 않는다 — 금액이 반복거래에서 read-through라
        작년에 끝난 할부금이 올해 12개월 계획에 그대로 잡힌다(recurring 경로와 같은 기준). 연동 항목의 금액·카테고리는
        저장된 작년 값이 아니라 지금 반복거래 값(read-through와 같게)
      - recurring: 활성 반복거래(수입·지출)로 항목 생성 — 저축 카테고리는 저축·투자 계획이 따로 있어 제외
      - recent_average / recent_year_average: today 기준 직전 3개월 / 12개월(이번 달 제외, 기록이 있는 달만 나눔)
        카테고리별 평균 실적으로 매달 같은 금액의 항목 생성 — 12개월은 경조사·연 1회 지출 같은 비정기 지출까지 담되,
        몇 달에만 쓴 비정기 카테고리는 평균 대신 쓴 달에 그 금액을 넣고 지출 묶음은 뺀다(`irregular_spending_service.plan_months`)
    """
    if source not in SEED_SOURCES:
        raise InvalidInputError(f"알 수 없는 source: {source}")
    created: list[tuple[str, AnnualPlanItem]] = []
    if source == "previous_year":
        for prev in list_items(db, year - 1):
            if prev.installment_total:
                continue
            recurring = prev.recurring_expense
            if recurring is not None and not recurring.is_active:
                continue
            monthly = {
                year_month_of(year, parse_year_month(mt.year_month).month): mt.target_amount
                for mt in prev.monthly_targets
            }
            category_id = prev.category_id
            if recurring is not None:
                # 연동 항목의 금액·카테고리는 반복거래에서 read-through — 저장된 작년 값은 그새 바뀐 금액(월세 인상 등)을
                # 모른다. 미리보기 합계가 저장 뒤 계획 화면과 같도록 지금 반복거래 값으로 채운다
                monthly = {ym: recurring.amount for ym in monthly if in_recurring_period(recurring, ym)}
                category_id = recurring.category_id
            if not monthly:
                continue
            item = _seed_item(
                year, prev.section, prev.name, category_id, prev.sort_order, updated_by, monthly,
                owner_user_id=copyable_owner(db, prev.owner_user_id),
                recurring_expense_id=prev.recurring_expense_id,
            )
            created.append((f"plan:{prev.id}", item))
    elif source == "recurring":
        for order, recurring in enumerate(recurring_service.list_recurring(db, active_only=True)):
            category = recurring.category
            if category is None or category.is_savings:
                continue
            monthly, linkable = _recurring_monthly_amounts(recurring, year)
            if not monthly:  # 그 해에 해당하는 달이 없다(이미 끝났거나 아직 시작 전)
                continue
            item = _seed_item(
                year, _section_for(category), recurring.name, category.id, order, updated_by, monthly,
                recurring_expense_id=recurring.id if linkable else None,
            )
            created.append((f"recurring:{recurring.id}", item))
    else:
        months = 12 if source == "recent_year_average" else 3
        averages = {
            **transaction_trend_service.trailing_average_by_category(
                db, today, months=months, type_="expense", active_months_only=True
            ),
            **transaction_trend_service.trailing_average_by_category(
                db, today, months=months, type_="income", active_months_only=True
            ),
        }
        irregular: dict[int, dict[str, Decimal]] | None = None
        if source == "recent_year_average":
            start, end = span_bounds(recent_month_starts(today, months, include_anchor=False))
            irregular = irregular_spending_service.plan_months(db, start, end, year)
        categories = {c.id: c for c in db.query(Category).filter(Category.id.in_(list(averages))).all()}
        for order, (category_id, avg) in enumerate(sorted(averages.items())):
            category = categories.get(category_id)
            amount = avg.quantize(Decimal("1"))
            if category is None or category.is_savings or amount <= 0:
                continue
            monthly = {year_month_of(year, m): amount for m in range(1, 13)}
            if irregular is not None and category.type == "irregular":
                monthly = irregular.get(category_id)
                if monthly is None:  # 지출 묶음에만 쓴 카테고리
                    continue
            item = _seed_item(year, _section_for(category), category.name, category.id, order, updated_by, monthly)
            created.append((f"category:{category.id}", item))
    return created


def seed_preview(db: Session, year: int, source: str, today: date) -> dict:
    """새해 마법사 미리보기 — 저장하지 않고 만들 항목을 보여 준다(부부가 고른 것만 `seed_year(keys=)`로 넣는다).
    이미 항목이 있는 해면 `has_items`(저장은 409)."""
    rows = []
    for key, item in _seed_candidates(db, year, source, uuid.UUID(int=0), today):
        total = sum((mt.target_amount for mt in item.monthly_targets), Decimal("0"))
        rows.append({
            "key": key,
            "section": item.section,
            "name": item.name,
            "category_id": item.category_id,
            "owner_user_id": item.owner_user_id,
            "recurring_linked": item.recurring_expense_id is not None,
            "months": len(item.monthly_targets),
            "year_months": sorted(mt.year_month for mt in item.monthly_targets),
            "monthly_average": whole_won(total / len(item.monthly_targets)),
            "year_total": total,
        })
    return {"year": year, "source": source, "has_items": bool(list_items(db, year)), "items": rows}


def seed_year(
    db: Session, year: int, source: str, updated_by: uuid.UUID, today: date, keys: list[str] | None = None
) -> int:
    """빈 해의 연간계획을 한 번에 채운다(계획 탭의 "새해 계획 시작" 마법사). 이미 항목이 있으면
    PlanAlreadyExistsError — 덮어쓰기/중복 생성을 막는다. `keys`를 주면 미리보기에서 고른 항목만(모르는 키는 무시,
    하나도 안 남으면 InvalidInputError), 없으면 전부. 만든 항목 수를 반환한다. 출처별 규칙은 `_seed_candidates`."""
    candidates = _seed_candidates(db, year, source, updated_by, today)
    if list_items(db, year):
        raise PlanAlreadyExistsError(f"{year}년 연간계획에 이미 항목이 있습니다.")
    if keys is not None:
        chosen = set(keys)
        candidates = [(key, item) for key, item in candidates if key in chosen]
        if not candidates:
            raise InvalidInputError("계획에 넣을 항목을 하나 이상 골라 주세요.")
    created = [item for _, item in candidates]
    db.add_all(created)
    db.commit()
    return len(created)


def plan_view(db: Session, year: int, today: date) -> dict:
    """연간 계획 화면 응답(`AnnualPlanListOut`) — 항목·연간 요약·카테고리 예산 대비 실적. 예산 상태는 가구가 바꾼
    임계값(`coaching_settings_service.budget_thresholds`)으로 계산한다."""
    items = list_items(db, year)
    warn_pct, critical_pct = coaching_settings_service.budget_thresholds(db)
    return {
        "year": year,
        "items": [item_to_out(item) for item in items],
        "summary": summary_for_year(db, year, today, warn_pct, critical_pct),
        "category_budgets": category_budget_vs_actual(db, year, warn_pct, critical_pct),
    }
