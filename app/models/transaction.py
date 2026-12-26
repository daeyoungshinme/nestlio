import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Numeric, String, func, select, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, aliased, column_property, mapped_column, relationship

from app.database import Base
from app.models.account import Account
from app.models.card import Card
from app.models.category import Category
from app.models.expense_project import ExpenseProjectItem
from app.models.savings_product import SavingsProduct
from app.models.tag import Tag, transaction_tags
from app.models.user import User
from app.utils.dates import now_kst

# 거래가 어떻게 생겼나 — 화면 손 입력·CSV 가져오기·반복거래 자동 생성. "사람이 방금 입력한 것"만 보는 알림
# (배우자 지출 하루 요약)이 가져오기·자동 생성분을 가른다.
TRANSACTION_SOURCES = ("manual", "import", "recurring")


class Transaction(Base):
    __tablename__ = "transactions"
    # 월 합계·추이(transaction_report_service·transaction_trend_service)는 유형 + 기간으로 거른다.
    __table_args__ = (Index("ix_household_transactions_type_transaction_date", "type", "transaction_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    # 부부별 집계(*_by_owner)·가계부 사람 필터
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True
    )
    # 카테고리별 집계·카테고리 삭제/구분 변경 가드
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    type: Mapped[str] = mapped_column(String(10))  # 'income' | 'expense'
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    transaction_date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # 반복거래별 이미 만든 회차(recurring_service — 매일 자동 생성·일정 변경·예정 회차)
    recurring_expense_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_expenses.id"), nullable=True, index=True
    )
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id"), nullable=True, index=True
    )
    savings_product_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "savings_products.id", name="fk_transactions_savings_product_id_savings_products"
        ),
        nullable=True,
        # 상품별 납입 실적(savings_product_plan_service.actuals_for_month 등)이 이 칸으로 거른다.
        index=True,
    )
    # 결제카드. 있으면 account_id·payment_method는 저장 시 카드에서 채운다(transaction_service.apply_card)
    card_id: Mapped[int | None] = mapped_column(ForeignKey("cards.id"), nullable=True, index=True)
    # 지출 묶음의 항목(결혼 준비 › 예식장 등). 저축이 아닌 지출에만 — transaction_validation.validate_project_item
    expense_project_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("expense_project_items.id"), nullable=True, index=True
    )
    # 환불(금액이 음수인 지출)의 원 거래 — transaction_refund_service. 원 거래를 지우면 연결만 풀린다.
    refund_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # 거래 나누기로 떼어 낸 조각이면 나누기 전의 거래 — transaction_split_service. 그 거래를 지우면 연결만 풀린다.
    split_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", name="fk_transactions_split_of_id_transactions", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # 대출 상환이면 그 대출과, 이 거래로 줄인 원금(되돌릴 때 이 값을 쓴다) — loan_repayment_service.
    # 대출은 있는데 원금이 NULL이면 잔액을 건드리지 않고 연결만 한 지난 상환(link_past)
    loan_id: Mapped[int | None] = mapped_column(
        ForeignKey("loans.id", name="fk_transactions_loan_id_loans"), nullable=True, index=True
    )
    loan_principal: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # 금액이 매번 다른 반복거래가 예상 금액으로 적은 거래 — 실제 금액을 확인하거나 금액을 고치면 풀린다
    # (transaction_service.confirm_amount·update_transaction)
    amount_estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # 외화로 냈으면 그 통화(app/constants/currencies.py)와 외화 금액 — 둘 다 있거나 둘 다 없다. 원화 `amount`가 정본이라
    # 합계·예산·정산은 이 칸을 보지 않는다(카드 청구액이 환율 계산과 다르면 원화를 그 값으로 고친다).
    foreign_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    foreign_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")  # TRANSACTION_SOURCES
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)

    user: Mapped["User"] = relationship(foreign_keys=[user_id], lazy="joined")
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_user_id], lazy="joined")
    category: Mapped["Category"] = relationship(lazy="joined")
    account: Mapped["Account | None"] = relationship(lazy="joined")
    savings_product: Mapped["SavingsProduct | None"] = relationship(lazy="joined")
    card: Mapped["Card | None"] = relationship(lazy="joined")
    expense_project_item: Mapped["ExpenseProjectItem | None"] = relationship(lazy="joined")
    # joined가 아니라 selectin — 여러 행 관계를 JOIN하면 거래 행이 곱해지고, 잠금 조회(FOR UPDATE)에도 끼어든다.
    tags: Mapped[list["Tag"]] = relationship(secondary=transaction_tags, lazy="selectin", order_by=Tag.name)

    # 비영속(트랜잭션 스코프) 플래그 — DB 컬럼이 아니다(그래서 Mapped 애노테이션을 붙이지 않는다).
    # growlio 잔액 반영이 best-effort로 실패했을 때 growlio_push_service.send_staged_for가 True로
    # 세팅하고, 라우터가 이를 읽어 응답 헤더(X-Growlio-Sync-Warning)로만 알린다.
    # TransactionOut 스키마에는 포함하지 않는다.
    growlio_sync_failed = False


_Refund = aliased(Transaction)
# 이 거래에 기록된 환불 합(양수, 없으면 0) — 목록 응답에 실어 화면이 남은 환불 가능액과 삭제 안내를 보여준다.
Transaction.refunded_amount = column_property(
    select(-func.coalesce(func.sum(_Refund.amount), 0))
    .where(_Refund.refund_of_id == Transaction.id)
    .correlate_except(_Refund)
    .scalar_subquery()
)
