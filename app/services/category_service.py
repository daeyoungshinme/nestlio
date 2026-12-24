from sqlalchemy.orm import Session

from app.constants.sort_order import DEFAULT_SORT_ORDER
from app.errors import ConflictError, InvalidInputError
from app.models.annual_plan_item import AnnualPlanItem
from app.models.category import Category
from app.models.recurring_expense import RecurringExpense
from app.models.transaction import Transaction


class CategoryKindInUseError(ConflictError):
    pass


class BudgetRolloverNotAllowedError(InvalidInputError):
    pass


def _apply_budget_rollover(category: Category, requested: bool | None) -> None:
    """이월은 예산 행이 있는 지출 카테고리만(저축 카테고리는 지출 실적에서 빠져 예산 행이 없다). 켜 달라고 했는데 안 되면 400,
    생략한 채 수입으로 바꾸면 조용히 끈다(옛 화면이 보낸 요청이 실패하지 않게)."""
    if requested is not None:
        category.budget_rollover = requested
    if category.budget_rollover and (category.kind != "expense" or category.is_savings):
        if requested:
            raise BudgetRolloverNotAllowedError("예산 이월은 지출 카테고리에만 켤 수 있어요.")
        category.budget_rollover = False


def list_categories(db: Session, active_only: bool = True, kind: str | None = None) -> list[Category]:
    query = db.query(Category)
    if active_only:
        query = query.filter(Category.is_active.is_(True))
    if kind is not None:
        query = query.filter(Category.kind == kind)
    return query.order_by(Category.type, Category.sort_order, Category.name).all()


def create_category(
    db: Session,
    name: str,
    type_: str,
    color: str,
    kind: str = "expense",
    benchmark_group: str | None = None,
    budget_rollover: bool | None = None,
) -> Category:
    category = Category(name=name, kind=kind, type=type_, color=color, sort_order=DEFAULT_SORT_ORDER, benchmark_group=benchmark_group)
    _apply_budget_rollover(category, budget_rollover)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def _ensure_kind_changeable(db: Session, category: Category) -> None:
    """쓰고 있는 카테고리의 수입↔지출은 바꿀 수 없다 — 지난 거래·반복거래의 유형과 어긋나 거래는 고칠 수 없고 반복거래는
    매일 자동 생성이 실패한다(`transaction_validation.validate_category_kind`). 저축 카테고리는 쓰임과 무관하게 지출이다."""
    if category.is_savings:
        raise CategoryKindInUseError("저축 카테고리는 수입으로 바꿀 수 없습니다.")
    for model in (Transaction, RecurringExpense, AnnualPlanItem):
        if db.query(model.id).filter(model.category_id == category.id).first() is not None:
            raise CategoryKindInUseError(
                "이미 쓰고 있는 카테고리는 수입·지출 종류를 바꿀 수 없습니다. 새 카테고리를 만들어 주세요."
            )


def update_category(
    db: Session,
    category_id: int,
    name: str,
    type_: str,
    color: str,
    kind: str | None = None,
    benchmark_group: str | None = None,
    budget_rollover: bool | None = None,
) -> Category | None:
    category = db.get(Category, category_id)
    if category is None:
        return None
    if kind is not None and kind != category.kind:
        _ensure_kind_changeable(db, category)
    category.name = name
    category.type = type_
    category.color = color
    if kind is not None:
        category.kind = kind
    category.benchmark_group = benchmark_group
    _apply_budget_rollover(category, budget_rollover)
    db.commit()
    db.refresh(category)
    return category


def deactivate_category(db: Session, category_id: int) -> bool:
    """대상이 있으면 비활성화하고 True, 없으면 False (라우터가 404로 변환)."""
    category = db.get(Category, category_id)
    if category is None:
        return False
    category.is_active = False
    db.commit()
    return True
