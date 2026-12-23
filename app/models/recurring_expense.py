import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.loan import Loan
from app.models.savings_product import SavingsProduct
from app.models.tag import Tag, recurring_expense_tags
from app.models.user import User
from app.utils.kr_holidays import shift_to_business_day


class RecurringExpense(Base):
    __tablename__ = "recurring_expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # 관리비·공과금처럼 금액이 매번 다르다 — amount는 예상 금액이고, 자동 생성 거래에 확인 전 표시(amount_estimated)를 남긴다
    amount_varies: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    type: Mapped[str] = mapped_column(
        String(10), default="expense", server_default="expense"
    )  # 'income' | 'expense'
    frequency: Mapped[str] = mapped_column(String(10))  # 'monthly' | 'weekly' | 'yearly'
    day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days_of_month: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reminder_days_before: Mapped[int] = mapped_column(Integer, default=3)
    # 일정상의 다음 회차. 주말·공휴일이면 옮겨 적는 반복거래(holiday_rule)도 이 값은 옮기기 전 날짜다 — 건너뛰기·미리 적기·
    # 주기 판정이 일정 기준으로 돌게. 실제로 적히는 날은 next_post_date.
    next_due_date: Mapped[date] = mapped_column(Date)
    # 회차가 주말·공휴일이면: "none" 그대로 / "next" 다음 평일(자동이체) / "prev" 전 평일(월급)
    holiday_rule: Mapped[str] = mapped_column(String(4), default="none", server_default="none")
    # 마지막으로 건너뛰거나 미리 적은 회차 — 되살릴 수 있을 때만 있다(다음 회차가 기록되거나 켜고 끄면 비운다)
    skipped_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # skipped_due_date 회차를 미리 적은 거래. 거래가 이 표를 FK로 가리켜 서로 물리지 않게 FK를 두지 않는다 —
    # 지운 거래의 id가 남을 수 있으니 쓸 때 있는지 본다
    recorded_transaction_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    # 저축 카테고리 반복거래가 납입할 저축·투자 상품. 자동 생성 거래에 그대로 넘겨 상품 잔액·growlio 반영이 오른다
    # (transaction_service.create_transaction). 저축 카테고리 지출일 때만(validate_savings_link).
    savings_product_id: Mapped[int | None] = mapped_column(
        ForeignKey("savings_products.id", name="fk_recurring_expenses_savings_product_id_savings_products"),
        nullable=True,
    )
    # 자동 생성 거래에 그대로 넘기는 결제 정보(transaction_service.create_transaction). 카드가 있으면 계좌·결제수단은
    # 거래를 만들 때 카드의 결제계좌·종류로 덮인다. 그 사이 비활성이 된 계좌·카드는 비우고 만든다(generate_due_transactions).
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", name="fk_recurring_expenses_account_id_accounts"), nullable=True
    )
    card_id: Mapped[int | None] = mapped_column(
        ForeignKey("cards.id", name="fk_recurring_expenses_card_id_cards"), nullable=True
    )
    # 대출 상환 반복거래 — 자동 생성 거래가 이 대출의 잔액을 원금만큼 줄인다(loan_repayment_service).
    loan_id: Mapped[int | None] = mapped_column(
        ForeignKey("loans.id", name="fk_recurring_expenses_loan_id_loans"), nullable=True
    )
    # 실제로 쓰는 사람(NULL = 공통). 기록자(created_by)와 다른 축 — 부부별 집계는 이 값으로 간다.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", name="fk_recurring_expenses_owner_user_id_users"), nullable=True
    )
    payment_method: Mapped[str | None] = mapped_column(String(50), nullable=True)

    category: Mapped["Category"] = relationship(lazy="joined")
    savings_product: Mapped["SavingsProduct | None"] = relationship(lazy="joined")
    account: Mapped["Account | None"] = relationship(lazy="joined")
    card: Mapped["Card | None"] = relationship(lazy="joined")
    loan: Mapped["Loan | None"] = relationship(lazy="joined")
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_user_id], lazy="joined")
    # 자동 생성 거래에 붙일 태그. 거래와 같이 selectin(joined면 행이 곱해진다)
    tags: Mapped[list["Tag"]] = relationship(secondary=recurring_expense_tags, lazy="selectin", order_by=Tag.name)

    def post_date(self, due: date) -> date:
        """일정상의 회차 `due`가 실제로 적히는 날(주말·공휴일이면 holiday_rule대로 옮긴 날)."""
        return shift_to_business_day(due, self.holiday_rule)

    @property
    def next_post_date(self) -> date:
        return self.post_date(self.next_due_date)
