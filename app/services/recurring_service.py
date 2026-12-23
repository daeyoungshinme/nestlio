import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.errors import ConflictError, InvalidInputError, PartialFailureError
from app.models.category import Category
from app.models.recurring_expense import RecurringExpense
from app.models.savings_product import SavingsProduct
from app.models.transaction import Transaction
from app.services import loan_repayment_service, tag_service
from app.services.transaction_service import apply_card, create_transaction, validate_references
from app.services.transaction_validation import validate_category_kind, validate_savings_link
from app.utils.dates import (
    add_months_with_day,
    advance_recurring_date,
    first_monthly_date_on_or_after,
    month_bounds,
    today_kst,
    week_bounds,
    year_bounds,
)
from app.utils.kr_holidays import MAX_SHIFT_DAYS
from app.utils.money import whole_won

logger = logging.getLogger(__name__)

# 일정을 바꾼 뒤 다음 기한을 다시 셀 때·재활성화 때 앞당기는 최대 횟수(주 단위 약 4.6년, 월 단위 20년).
_ADVANCE_GUARD = 240
# 바꾸면 다음 기한을 다시 계산해야 하는 일정 칸.
_SCHEDULE_FIELDS = ("frequency", "start_date", "days_of_month")
# 금액이 매번 다른 반복거래의 예상 금액 제안 — 최근 확인된 실제 금액 몇 건의 평균, 최소 몇 건, 얼마 이상 다를 때만.
_SUGGESTION_SAMPLE = 3
_SUGGESTION_MIN_SAMPLES = 2
_SUGGESTION_MIN_GAP = Decimal("1000")
# 자동 생성 거래로 넘기는 결제 칸.
_PAYMENT_FIELDS = frozenset({"account_id", "card_id", "owner_user_id", "payment_method"})


class RecurringNothingLeftError(InvalidInputError):
    pass


class RecurringRecordDateError(InvalidInputError):
    """미리 적기의 낸 날짜가 오늘보다 뒤."""


class RecurringSavingsProductError(InvalidInputError):
    """연결할 저축상품이 없거나 비활성 — 그대로 두면 매달 자동 생성이 실패한다."""


def _validate_savings_product(db: Session, category_id: int, type_: str, savings_product_id: int | None) -> None:
    validate_savings_link(db, category_id, type_, savings_product_id)
    if savings_product_id is None:
        return
    product = db.get(SavingsProduct, savings_product_id)
    if product is None or not product.is_active:
        raise RecurringSavingsProductError("저축상품을 찾을 수 없습니다.")


class RecurringEndedError(ConflictError):
    """종료일이 지나 더 이상 기한이 없는 고정지출 — 재활성화해도 다음 생성 때 바로 다시 꺼진다."""


class RecurringSkipConflictError(ConflictError):
    """건너뛰려던 회차가 이미 다음 기한이 아니다(그 사이 자동 생성됐거나 다른 화면에서 건너뜀·일정 변경)."""


def _payment_fields_for_new(
    db: Session, account_id: int | None, card_id: int | None, owner_user_id: uuid.UUID | None, payment_method: str | None
) -> tuple[int | None, str | None]:
    """새 반복거래의 (account_id, payment_method). 카드가 있으면 카드의 결제계좌·종류로 덮는다(거래 입력과 같음)."""
    if card_id is not None:
        account_id, payment_method = apply_card(db, card_id)
    validate_references(db, None if card_id is not None else account_id, None, owner_user_id)
    return account_id, payment_method


def _apply_payment_update(db: Session, recurring: RecurringExpense, fields: dict) -> None:
    """수정에서 결제 칸 — 거래 수정과 같은 규칙: **새로 지정하는** 계좌·카드·쓴 사람만 활성 검사, 카드가 바뀌면
    결제계좌·종류를 카드에서 다시 복사, 카드가 그대로면 저장된 값을 유지한다(비활성이 된 카드의 반복거래도 이름 등은 고칠 수 있게)."""
    new_account_id = fields.get("account_id", recurring.account_id)
    new_card_id = fields.get("card_id", recurring.card_id)
    validate_references(
        db,
        None if new_card_id is not None else new_account_id,
        None,
        fields.get("owner_user_id", recurring.owner_user_id),
        new_account=new_account_id != recurring.account_id,
        current_owner=recurring.owner_user_id,
    )
    if new_card_id is not None and new_card_id != recurring.card_id:
        fields["account_id"], fields["payment_method"] = apply_card(db, new_card_id)
    elif new_card_id is not None:
        fields["account_id"], fields["payment_method"] = recurring.account_id, recurring.payment_method


def _payment_for_generation(recurring: RecurringExpense) -> dict:
    """자동 생성 거래에 넘길 결제 칸. 그 사이 비활성이 된 카드·계좌, 제거된 쓴 사람은 비우고 만든다 — 저축상품처럼
    매일 실패하지 않게(create_transaction은 새 거래라 모두 활성 검사를 한다). 카드가 살아 있으면 계좌·결제수단은
    create_transaction이 카드의 **지금** 결제계좌·종류로 채운다."""
    card_active = recurring.card is not None and recurring.card.is_active
    account_active = recurring.account is not None and recurring.account.is_active
    owner_active = recurring.owner is not None and recurring.owner.removed_at is None
    return {
        "card_id": recurring.card_id if card_active else None,
        "account_id": recurring.account_id if account_active else None,
        "payment_method": recurring.payment_method,
        "owner_user_id": recurring.owner_user_id if owner_active else None,
    }


def _post(db: Session, recurring: RecurringExpense, *, transaction_date: date, **kwargs) -> Transaction:
    """반복거래 한 회차를 거래로 적는다(자동 생성·미리 적기 공용). create_transaction이 커밋하므로 다음 기한은 먼저 옮겨 둔다.
    자동 생성은 `transaction_date`에 옮겨 적는 날(`post_date`)을 넘긴다."""
    return create_transaction(
        db,
        category_id=recurring.category_id,
        type_=recurring.type,
        transaction_date=transaction_date,
        description=recurring.name,
        recurring_expense_id=recurring.id,
        source="recurring",
        # 그 사이 상품을 비활성화했으면 상품 없이(저축 카테고리 거래로) 만든다 — 매일 실패하지 않게.
        savings_product_id=recurring.savings_product_id
        if recurring.savings_product is not None and recurring.savings_product.is_active
        else None,
        # 비활성이 됐거나 이자율을 지운 대출도 같다 — 연결 없이 만든다.
        loan_id=recurring.loan_id if loan_repayment_service.is_linkable(recurring.loan) else None,
        tags=[tag.name for tag in recurring.tags],
        **_payment_for_generation(recurring),
        **kwargs,
    )


def _first_due_date(start_date: date, days_of_month: list[int] | None) -> date:
    """create_recurring의 첫 기한 규칙 — 여러 날짜(days_of_month)면 시작일 이후 첫 지정일, 아니면 시작일."""
    return first_monthly_date_on_or_after(start_date, days_of_month) if days_of_month else start_date


def _jump_near(due: date, floor: date, frequency: str, day_of_month: int | None, days_of_month: list[int] | None) -> date:
    """`floor` 바로 전 주기의 회차까지 한 번에 건너뛴다 — 한 회차씩 세면 오래된 시작일(매주 4.6년 넘게)은 앞당기는 횟수
    상한에 걸려 다음 기한이 과거에 남는다(자동 기록이 지난 회차를 한꺼번에 적는다). 건너뛴 날도 일정의 회차다."""
    if due >= floor:
        return due
    if frequency == "weekly":
        return due + timedelta(weeks=(floor - due).days // 7)
    months = (floor.year - due.year) * 12 + floor.month - due.month - 1
    if frequency == "yearly":
        months -= months % 12
    if months <= 0:
        return due
    if frequency == "monthly" and days_of_month:
        return first_monthly_date_on_or_after(add_months_with_day(due, months, 1), days_of_month)
    return add_months_with_day(due, months, day_of_month or due.day)


def _advance_until(db: Session, recurring: RecurringExpense, due: date, today: date) -> date:
    """`due`를 오늘 이후의, 아직 적거나 넘기지 않은 기한까지 앞당긴다 — 소급분을 한꺼번에 만들거나 오늘 이미 만든
    기한을 다시 만들지 않게. 건너뛰거나 미리 적은 회차(`skipped_due_date`)까지도 지난 것으로 본다. 주말·공휴일이라
    옮겨 적는 회차는 옮긴 날로 지났는지·적혔는지 본다."""
    skipped = recurring.skipped_due_date
    generated = {
        tx_date
        for (tx_date,) in db.query(Transaction.transaction_date).filter(
            Transaction.recurring_expense_id == recurring.id,
            Transaction.transaction_date >= today - timedelta(days=MAX_SHIFT_DAYS),
        )
    }
    due = _jump_near(due, today, recurring.frequency, recurring.day_of_month, recurring.days_of_month)
    guard = 0
    while (
        recurring.post_date(due) < today
        or due in generated
        or recurring.post_date(due) in generated
        or (skipped and due <= skipped)
    ) and guard < _ADVANCE_GUARD:
        guard += 1
        due = advance_recurring_date(due, recurring.frequency, recurring.day_of_month, recurring.days_of_month)
    return due


def _once_a_period(recurring: RecurringExpense) -> bool:
    """주기(매주는 월~일 한 주, 매달은 한 달, 매년은 한 해)마다 한 번 적히는가 — 한 달에 여러 날이면 아니다."""
    return recurring.frequency != "monthly" or len(recurring.days_of_month or []) <= 1


def _period_bounds(day: date, frequency: str) -> tuple[date, date]:
    if frequency == "weekly":
        return week_bounds(day)
    if frequency == "yearly":
        return year_bounds(day.year)
    return month_bounds(day)


def _first_open_period(db: Session, recurring: RecurringExpense) -> date | None:
    """주기마다 한 번인 반복거래에서 아직 적거나 넘기지 않은 첫 주기의 첫날(적은 적이 없으면 None). 일정을 바꾸기 **전에**
    부른다 — 이번 달 10일분을 적은 뒤 20일로, 이번 주 월요일분을 적은 뒤 금요일로 바꾸면 같은 달·주에 한 번 더 생기지
    않게. 거래 날짜는 실제 빠진 날로 다음 주기에 밀려 있을 수 있어(CSV 가져오기, 다음 평일로 옮겨 적기), 지금 다음 기한의
    주기보다 뒤로는 보지 않는다. 전 평일로 옮겨 적으면 거래가 앞 주기에 있을 수 있어(1일분을 지난달 말에) 옮기는 거리만큼
    뒤의 회차까지 적은 것으로 본다."""
    if not _once_a_period(recurring):
        return None
    last_posted = (
        db.query(func.max(Transaction.transaction_date)).filter(Transaction.recurring_expense_id == recurring.id).scalar()
    )
    if last_posted is not None and recurring.holiday_rule == "prev":
        last_posted += timedelta(days=MAX_SHIFT_DAYS)
    handled = [d for d in (last_posted, recurring.skipped_due_date) if d is not None]
    if not handled:
        return None
    frequency = recurring.frequency
    after_handled = _period_bounds(max(handled), frequency)[1] + timedelta(days=1)
    return min(after_handled, _period_bounds(recurring.next_due_date, frequency)[0])


def list_recurring(db: Session, active_only: bool = True) -> list[RecurringExpense]:
    query = db.query(RecurringExpense)
    if active_only:
        query = query.filter(RecurringExpense.is_active.is_(True))
    return query.order_by(RecurringExpense.next_due_date).all()


def amount_suggestions(db: Session) -> list[dict]:
    """금액이 매번 다른(`amount_varies`) 켜진 반복거래마다 최근 확인된 실제 금액 평균이 예상 금액과 꽤 다르면 제안한다.
    실제 금액 = 그 반복거래로 생긴 거래 중 확인한 것(`amount_estimated` 아님)의 금액. 나눈 거래는 원래 낸 돈을 알 수 없어
    빼고, 환불(음수)도 뺀다. 예상 금액이 그대로 남으면 계획·이번 달 남은 돈·자동 기록이 계속 어긋난다."""
    varies = (
        db.query(RecurringExpense)
        .filter(RecurringExpense.is_active.is_(True), RecurringExpense.amount_varies.is_(True))
        .order_by(RecurringExpense.next_due_date, RecurringExpense.id)
        .all()
    )
    if not varies:
        return []
    piece = aliased(Transaction)
    rows = (
        db.query(Transaction.recurring_expense_id, Transaction.amount)
        .filter(
            Transaction.recurring_expense_id.in_([r.id for r in varies]),
            Transaction.amount_estimated.is_(False),
            Transaction.amount > 0,
            ~select(piece.id).where(piece.split_of_id == Transaction.id).exists(),
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
    )
    recent: dict[int, list[Decimal]] = {}
    for recurring_id, amount in rows:
        amounts = recent.setdefault(recurring_id, [])
        if len(amounts) < _SUGGESTION_SAMPLE:
            amounts.append(amount)
    out = []
    for recurring in varies:
        amounts = recent.get(recurring.id, [])
        if len(amounts) < _SUGGESTION_MIN_SAMPLES:
            continue
        average = whole_won(sum(amounts) / len(amounts))
        if abs(average - recurring.amount) < _SUGGESTION_MIN_GAP:
            continue
        out.append(
            {
                "recurring_id": recurring.id,
                "name": recurring.name,
                "amount": recurring.amount,
                "suggested_amount": average,
                "sample_count": len(amounts),
            }
        )
    return out


def _not_past_end():
    """다음 기한이 종료일을 넘은 반복거래는 더 생성되지 않으므로 예정 목록·캘린더에 보이지 않게 한다 — 자동 생성은
    기한이 지나야 비활성으로 바꾸므로(generate_due_transactions) 그 전까지 남아 있는 행도 숨긴다."""
    return or_(RecurringExpense.end_date.is_(None), RecurringExpense.next_due_date <= RecurringExpense.end_date)


def upcoming(db: Session, within_days: int = 14, today: date | None = None) -> list[RecurringExpense]:
    """`within_days` 안에 다음 회차가 적힐(옮겨 적는 날 기준) 켜진 반복거래, 적히는 날 순."""
    today = today or today_kst()
    horizon = today + timedelta(days=within_days)
    candidates = (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.is_active.is_(True),
            RecurringExpense.next_due_date <= horizon + timedelta(days=MAX_SHIFT_DAYS),
            _not_past_end(),
        )
        .order_by(RecurringExpense.next_due_date, RecurringExpense.id)
        .all()
    )
    return sorted((r for r in candidates if r.next_post_date <= horizon), key=lambda r: (r.next_post_date, r.id))


def occurrences_in_range(db: Session, range_start: date, range_end: date) -> list[tuple[RecurringExpense, list[date]]]:
    """기간 안에 회차가 있는 활성 반복거래와 그 회차들(다음 기한부터, 종료일까지) — 캘린더가 다음 달 이후의 회차와
    한 달에 여러 번 나가는 회차도 보이게. 다음 기한 전 회차는 이미 거래로
    만들어졌거나 건너뛴 것이라 넣지 않는다. 날짜는 실제로 적히는 날(주말·공휴일이면 옮긴 날)이다."""
    candidates = (
        db.query(RecurringExpense)
        .filter(
            RecurringExpense.is_active.is_(True),
            RecurringExpense.next_due_date <= range_end + timedelta(days=MAX_SHIFT_DAYS),
            _not_past_end(),
        )
        .order_by(RecurringExpense.next_due_date, RecurringExpense.id)
        .all()
    )
    out = []
    for recurring in candidates:
        dates = [d for d in post_dates_until(recurring, range_end) if d >= range_start]
        if dates:
            out.append((recurring, dates))
    return out


def occurrences_until(recurring: RecurringExpense, end: date) -> list[date]:
    """다음 기한부터 `end`(종료일이 더 이르면 종료일)까지 모든 회차."""
    if recurring.end_date is not None:
        end = min(end, recurring.end_date)
    dates = []
    due = recurring.next_due_date
    while due <= end and len(dates) < _ADVANCE_GUARD:
        dates.append(due)
        due = advance_recurring_date(due, recurring.frequency, recurring.day_of_month, recurring.days_of_month)
    return dates


def post_dates_until(recurring: RecurringExpense, end: date) -> list[date]:
    """다음 기한부터 실제로 적히는 날이 `end`까지인 회차들의 적히는 날 — 전 평일로 옮기면 `end` 조금 뒤의 회차도 든다."""
    dates = occurrences_until(recurring, end + timedelta(days=MAX_SHIFT_DAYS))
    return [day for day in (recurring.post_date(d) for d in dates) if day <= end]


def pending_occurrences(db: Session, start: date, end: date) -> list[tuple[RecurringExpense, list[date]]]:
    """켜진 반복거래마다 [start, end]에서 아직 거래가 만들어지지 않은 회차. 기한이 지났는데 자동 기록이 밀린 회차도
    곧 기록될 돈이라 포함한다. 날짜는 실제로 적히는 날(주말·공휴일이면 옮긴 날)이다."""
    generated = {
        (recurring_id, tx_date)
        for recurring_id, tx_date in db.query(Transaction.recurring_expense_id, Transaction.transaction_date).filter(
            Transaction.recurring_expense_id.isnot(None),
            Transaction.transaction_date >= start,
            Transaction.transaction_date <= end,
        )
    }
    result = []
    for recurring in db.query(RecurringExpense).filter(
        RecurringExpense.is_active.is_(True), RecurringExpense.next_due_date <= end + timedelta(days=MAX_SHIFT_DAYS)
    ):
        dates = [d for d in post_dates_until(recurring, end) if d >= start and (recurring.id, d) not in generated]
        if dates:
            result.append((recurring, dates))
    return result


def create_recurring(
    db: Session,
    name: str,
    category_id: int,
    amount: Decimal,
    frequency: str,
    start_date: date,
    created_by: uuid.UUID,
    end_date: date | None = None,
    reminder_days_before: int = 3,
    type_: str = "expense",
    days_of_month: list[int] | None = None,
    savings_product_id: int | None = None,
    account_id: int | None = None,
    card_id: int | None = None,
    owner_user_id: uuid.UUID | None = None,
    payment_method: str | None = None,
    tags: list[str] | None = None,
    loan_id: int | None = None,
    amount_varies: bool = False,
    holiday_rule: str = "none",
    first_due_from: date | None = None,
) -> RecurringExpense:
    """`first_due_from`(보통 오늘)을 주면 그 전 회차는 적지 않고 그날 이후 첫 회차부터 적는다 — 시작일이 지난 채 등록하면
    지난 회차가 자동 기록 때 한꺼번에 적히는데, 그동안 손으로 적은 내역과 겹치기 쉽다. 비우면 시작일부터(지난 회차도) 적는다.
    앞당기면 종료일까지 남는 회차가 없을 때는 400."""
    # 어긋난 채 등록되면 generate_due_transactions가 예외를 삼키고 매번 거래를 만들지 못한다.
    validate_category_kind(db, category_id, type_)
    _validate_savings_product(db, category_id, type_, savings_product_id)
    loan_repayment_service.validate_link(db, category_id, type_, loan_id)
    account_id, payment_method = _payment_fields_for_new(db, account_id, card_id, owner_user_id, payment_method)
    day_of_month = min(days_of_month) if days_of_month else start_date.day
    next_due_date = first_monthly_date_on_or_after(start_date, days_of_month) if days_of_month else start_date
    if first_due_from is not None:
        next_due_date = _jump_near(next_due_date, first_due_from, frequency, day_of_month, days_of_month)
        # 지난 회차는 일정상의 날짜로 센다 — 등록 폼이 미리 보여 주는 "지난 N회"·"○일부터"(공휴일 표를 모른다)와 같게
        while next_due_date < first_due_from:
            next_due_date = advance_recurring_date(next_due_date, frequency, day_of_month, days_of_month)
        if end_date is not None and next_due_date > end_date:
            raise RecurringNothingLeftError(
                "종료일까지 앞으로 적힐 회차가 없어요. 지난 회차를 적으려면 '지난 회차도 지금 적기'를 켜 주세요."
            )
    recurring = RecurringExpense(
        name=name,
        category_id=category_id,
        amount=amount,
        amount_varies=amount_varies,
        type=type_,
        frequency=frequency,
        day_of_month=day_of_month,
        days_of_month=days_of_month,
        start_date=start_date,
        end_date=end_date,
        reminder_days_before=reminder_days_before,
        next_due_date=next_due_date,
        holiday_rule=holiday_rule,
        created_by=created_by,
        is_active=True,
        savings_product_id=savings_product_id,
        loan_id=loan_id,
        account_id=account_id,
        card_id=card_id,
        owner_user_id=owner_user_id,
        payment_method=payment_method,
        tags=tag_service.resolve_tags(db, tags or []),
    )
    db.add(recurring)
    db.commit()
    db.refresh(recurring)
    return recurring


def update_recurring(db: Session, recurring_id: int, today: date | None = None, **fields) -> RecurringExpense | None:
    """일정(주기·시작일·지정일)을 바꾸면 다음 기한을 새 일정으로 다시 계산한다(오늘 이후, 이미 만든 기한 제외,
    주기는 그대로이고 주기마다 한 번이면 이미 적은 주·달·해도 제외) —
    그대로 두면 매달 25일 → 5일로 바꿔도 이번 달 25일에 한 번 더 생성되고, 시작일을 미래로 옮겨도 예전 기한에 생겼다."""
    today = today or today_kst()
    recurring = db.get(RecurringExpense, recurring_id)
    if recurring is None:
        return None
    category_id = fields.get("category_id", recurring.category_id)
    type_ = fields.get("type", recurring.type)
    validate_category_kind(db, category_id, type_)
    tag_names = fields.pop("tags", None)  # None(생략·null)이면 기존 태그 유지
    if "savings_product_id" in fields and fields["savings_product_id"] != recurring.savings_product_id:
        _validate_savings_product(db, category_id, type_, fields["savings_product_id"])
    else:
        # 카테고리·유형만 바뀌어도 기존 연결이 여전히 유효한지 본다(비활성 상품은 그대로 둬도 된다).
        validate_savings_link(db, category_id, type_, fields.get("savings_product_id", recurring.savings_product_id))
    if "loan_id" in fields:
        loan_repayment_service.validate_link(
            db, category_id, type_, fields["loan_id"], new_link=fields["loan_id"] != recurring.loan_id
        )
    elif not loan_repayment_service.link_allowed(db.get(Category, category_id), type_):
        fields["loan_id"] = None  # 이 칸을 모르는 옛 화면이 수입·저축으로 바꾼 경우
    if fields.keys() & _PAYMENT_FIELDS:
        _apply_payment_update(db, recurring, fields)
    # day_of_month(단일 앵커 일자)는 days_of_month/start_date에서 파생된다 — create_recurring과
    # 같은 규칙을 여기서도 적용해 라우터가 계산하지 않게 한다.
    if "days_of_month" in fields or "start_date" in fields:
        days = fields.get("days_of_month", recurring.days_of_month)
        # 지정일을 비우면 시작일 기준으로 돌아간다(예전 최소 지정일이 남으면 25일 → 5일로 바뀐다).
        fields["day_of_month"] = min(days) if days else fields.get("start_date", recurring.start_date).day
    schedule_changed = any(key in fields and fields[key] != getattr(recurring, key) for key in _SCHEDULE_FIELDS)
    open_from = _first_open_period(db, recurring) if schedule_changed else None
    old_frequency = recurring.frequency
    for key, value in fields.items():
        setattr(recurring, key, value)
    if tag_names is not None:
        recurring.tags = tag_service.resolve_tags(db, tag_names)
    if schedule_changed:
        # 주기 자체를 바꾸면(매주 → 매달) 지난 주기를 견줄 수 없어 오늘 이후로만 본다
        same_period = open_from is not None and recurring.frequency == old_frequency and _once_a_period(recurring)
        recurring.next_due_date = _advance_until(
            db,
            recurring,
            _first_due_date(recurring.start_date, recurring.days_of_month),
            max(today, open_from) if same_period else today,
        )
        _move_skipped(recurring, same_period=same_period)
    db.commit()
    db.refresh(recurring)
    return recurring


def deactivate_recurring(db: Session, recurring_id: int) -> bool:
    """비활성화했으면 True, 없는 고정지출이면 False(라우터가 404로 바꾼다)."""
    recurring = db.get(RecurringExpense, recurring_id)
    if recurring is None:
        return False
    recurring.is_active = False
    _forget_skipped(recurring)
    db.commit()
    return True


def _lock(db: Session, recurring_id: int) -> RecurringExpense | None:
    """자동 생성 잡과 겹치면 같은 기한을 두 번 움직인다 — 행을 잠그고 본다(lazy="joined" 관계가 있어 id만 잠근다)."""
    locked = db.execute(
        select(RecurringExpense.id).where(RecurringExpense.id == recurring_id).with_for_update()
    ).scalar_one_or_none()
    return None if locked is None else db.get(RecurringExpense, recurring_id, populate_existing=True)


def _forget_skipped(recurring: RecurringExpense) -> None:
    recurring.skipped_due_date = None
    recurring.recorded_transaction_id = None


def _move_skipped(recurring: RecurringExpense, *, same_period: bool) -> None:
    """일정을 바꾼 뒤 넘긴 회차도 새 일정으로 — 전·후 모두 같은 주기에 한 번이면 같은 주·달·해의 새 날짜로 옮긴다(되살렸을
    때 그 주기에 한 번만 적히고, 또 바꿔도 그 주기를 지난 것으로 안다). 새 시작 주기 전이거나 주기가 바뀌면 되살릴 자리가
    없어 비운다."""
    skipped = recurring.skipped_due_date
    if skipped is None:
        return
    frequency, start = recurring.frequency, recurring.start_date
    if not same_period or skipped < _period_bounds(start, frequency)[0]:
        _forget_skipped(recurring)
        return
    period_start = _period_bounds(skipped, frequency)[0]
    if frequency == "weekly":
        recurring.skipped_due_date = period_start + timedelta(days=start.weekday())
    elif frequency == "yearly":
        recurring.skipped_due_date = add_months_with_day(period_start, start.month - 1, recurring.day_of_month or start.day)
    else:
        recurring.skipped_due_date = add_months_with_day(skipped, 0, recurring.day_of_month or skipped.day)


def _pass_next(db: Session, recurring: RecurringExpense, due_date: date) -> None:
    """잠근 반복거래의 다음 기한을 한 회차 넘긴다(커밋은 부른 쪽). 화면이 본 회차가 다음 기한이 아니면 409."""
    if not recurring.is_active or recurring.next_due_date != due_date:
        db.rollback()
        raise RecurringSkipConflictError("이미 지나갔거나 바뀐 회차예요. 새로고침한 뒤 다시 시도해 주세요.")
    recurring.next_due_date = advance_recurring_date(
        due_date, recurring.frequency, recurring.day_of_month, recurring.days_of_month
    )
    _forget_skipped(recurring)
    recurring.skipped_due_date = due_date
    if recurring.end_date and recurring.next_due_date > recurring.end_date:
        recurring.is_active = False


def skip_next(db: Session, recurring_id: int, due_date: date) -> RecurringExpense | None:
    """다음 회차(`due_date`) 하나를 거래 없이 건너뛴다 — 다음 기한만 한 회차 앞당긴다. 화면이 본 회차와 지금 다음 기한이
    다르면 409(낡은 화면·자동 생성과 겹쳐 두 회차를 건너뛰지 않게). 앞당긴 기한이 종료일을 넘으면 마지막 회차를 건너뛴
    것이라 끈다(generate_due_transactions와 같은 기준). 없는 반복거래면 None(404)."""
    recurring = _lock(db, recurring_id)
    if recurring is None:
        return None
    _pass_next(db, recurring, due_date)
    db.commit()
    db.refresh(recurring)
    return recurring


def record_early(
    db: Session,
    recurring_id: int,
    due_date: date,
    *,
    user_id: uuid.UUID,
    amount: Decimal,
    transaction_date: date,
    today: date,
    bearer_token: str | None = None,
) -> Transaction | None:
    """다음 회차(`due_date`)를 예정일 전에 실제 낸 날짜·금액으로 적고, 예정일에는 또 적지 않게 넘긴다(거래 저장과 같은
    커밋). 넘긴 회차는 건너뛰기처럼 `skipped_due_date`에 남아 거래를 지운 뒤 `unskip`으로 되살릴 수 있다. 없는
    반복거래면 None(404), 화면이 본 회차와 다르면 409."""
    if transaction_date > today:
        raise RecurringRecordDateError("낸 날짜는 오늘까지만 고를 수 있어요.")
    recurring = _lock(db, recurring_id)
    if recurring is None:
        return None
    _pass_next(db, recurring, due_date)
    tx = _post(
        db, recurring, user_id=user_id, amount=amount, transaction_date=transaction_date, bearer_token=bearer_token
    )
    recurring.recorded_transaction_id = tx.id  # 되살리기 전 확인용 — 거래 id는 저장된 뒤에야 안다
    db.commit()
    return tx


def unskip(db: Session, recurring_id: int, due_date: date) -> RecurringExpense | None:
    """마지막으로 건너뛴 회차(`due_date`)를 되살린다 — 다음 기한을 그 회차로 되돌려 예정일(이미 지났으면 다음 자동 기록
    때)에 거래가 생긴다. 마지막 회차를 건너뛰어 꺼진 것이면 다시 켠다. 그 뒤 다음 회차가 기록됐거나 켜고 끄면
    `skipped_due_date`가 비어 409, 미리 적은 거래가 아직 있어도 409(두 번 적힌다). 없는 반복거래면 None(404)."""
    recurring = _lock(db, recurring_id)
    if recurring is None:
        return None
    if recurring.skipped_due_date != due_date:
        db.rollback()
        raise RecurringSkipConflictError("되살릴 수 없는 회차예요. 새로고침한 뒤 다시 확인해 주세요.")
    if recurring.recorded_transaction_id is not None and db.get(Transaction, recurring.recorded_transaction_id):
        db.rollback()
        raise RecurringSkipConflictError("미리 적은 내역이 가계부에 있어요. 그 내역을 먼저 지워 주세요. 그대로 되살리면 두 번 적혀요.")
    recurring.next_due_date = due_date
    _forget_skipped(recurring)
    recurring.is_active = True  # 직접 중지하면 skipped_due_date를 비우므로, 꺼져 있다면 마지막 회차를 건너뛴 탓이다
    db.commit()
    db.refresh(recurring)
    return recurring


def reactivate_recurring(db: Session, recurring_id: int, today: date | None = None) -> RecurringExpense | None:
    """deactivate_recurring의 대칭 함수. 비활성 기간 동안 밀린 next_due_date를 오늘 이후로
    앞당겨서, 재활성화 직후 generate_due_transactions가 소급분을 한꺼번에 만들어버리지
    않게 한다. 앞당긴 기한이 종료일을 넘으면 RecurringEndedError(409) — 켜도 다음 생성 때 조용히 다시 꺼진다."""
    today = today or today_kst()
    recurring = db.get(RecurringExpense, recurring_id)
    if recurring is None:
        return None
    next_due = _jump_near(
        recurring.next_due_date, today, recurring.frequency, recurring.day_of_month, recurring.days_of_month
    )
    guard = 0
    while recurring.post_date(next_due) < today and guard < _ADVANCE_GUARD:
        guard += 1
        next_due = advance_recurring_date(next_due, recurring.frequency, recurring.day_of_month, recurring.days_of_month)
    if recurring.end_date and next_due > recurring.end_date:
        raise RecurringEndedError("종료일이 지난 고정지출이에요. 종료일을 먼저 바꾼 뒤 다시 켜 주세요.")
    recurring.next_due_date = next_due
    _forget_skipped(recurring)
    recurring.is_active = True
    db.commit()
    db.refresh(recurring)
    return recurring


def generate_due_transactions(db: Session, today: date | None = None) -> list[Transaction]:
    """Post a transaction for every active recurring expense whose next_due_date has arrived,
    then roll next_due_date forward. Safe to call repeatedly (idempotent per due date).
    주말·공휴일이라 옮겨 적는 반복거래는 옮긴 날(`post_date`)이 오면 그 날짜로 적는다 — 전 평일이면 기한보다 먼저.
    항목 하나가 실패해도 나머지는 만들고, 끝에 PartialFailureError로 알린다(잡이 실패로 보이게)."""
    today = today or today_kst()
    due_items = [
        recurring
        for recurring in db.query(RecurringExpense).filter(
            RecurringExpense.is_active.is_(True),
            RecurringExpense.next_due_date <= today + timedelta(days=MAX_SHIFT_DAYS),
        )
        if recurring.next_post_date <= today
    ]
    created: list[Transaction] = []
    failed = 0
    for recurring in due_items:
        try:
            # a recurring expense can be overdue by more than one period (e.g. app was off) -
            # post one transaction per elapsed period rather than skipping ahead silently.
            guard = 0
            while recurring.next_post_date <= today and guard < 24:
                guard += 1
                if recurring.end_date and recurring.next_due_date > recurring.end_date:
                    recurring.is_active = False
                    break
                # 다음 기한을 먼저 전진시켜 두면 create_transaction의 commit이 거래와 기한 전진을 한
                # 트랜잭션으로 저장한다. 거래만 커밋되고 전진은 뒤 항목의 commit에 얹혀 있으면, 뒤 항목
                # 실패 시 rollback이 전진만 되돌려 다음 실행에서 같은 기한이 이중 기장된다.
                due_date = recurring.next_due_date
                recurring.next_due_date = advance_recurring_date(
                    due_date, recurring.frequency, recurring.day_of_month, recurring.days_of_month
                )
                _forget_skipped(recurring)  # 뒤 회차가 기록됐으니 되살리면 이 회차까지 또 만들게 된다
                tx = _post(
                    db,
                    recurring,
                    user_id=recurring.created_by,
                    amount=recurring.amount,
                    transaction_date=recurring.post_date(due_date),
                    amount_estimated=recurring.amount_varies,
                )
                created.append(tx)
            if recurring.end_date and recurring.next_due_date > recurring.end_date:
                # 마지막 회차를 만든 직후 끈다 — 다음 기한(종료일 뒤)까지 기다리면 그 사이 예정 목록에 남는다.
                recurring.is_active = False
        except Exception:
            # idempotent per due date — a failed recurring is simply retried on the next run,
            # so one bad item shouldn't block the rest of due_items from being posted. Roll back
            # so a failed flush/commit above doesn't poison the session for the remaining items.
            db.rollback()
            failed += 1
            logger.exception("고정지출 거래 생성 실패: %s", recurring.name)
    db.commit()
    if failed:
        raise PartialFailureError("고정지출 거래 생성", failed, len(created))
    return created
