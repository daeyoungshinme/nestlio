import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, false, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.dates import now_kst


class SavingsProduct(Base):
    __tablename__ = "savings_products"
    # growlio 계좌 하나는 활성 행 하나에만 연결한다 — 같은 계좌가 둘이면 잔액이 순자산에 두 번 잡히고 입출금도
    # 두 번 나간다. 가져오기 연타·동시 요청은 서비스의 사전 검사를 둘 다 통과하므로 DB가 마지막으로 막는다.
    __table_args__ = (
        Index(
            "uq_savings_products_active_growlio_account_id",
            "growlio_account_id",
            unique=True,
            postgresql_where=text("is_active AND growlio_account_id IS NOT NULL"),
            sqlite_where=text("is_active AND growlio_account_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    current_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    monthly_saving_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    product_type: Mapped[str] = mapped_column(
        String(20), default="savings", server_default="savings"
    )  # 'savings' | 'investment' | 'real_estate' | 'emergency_fund'
    # 투자/부동산 전용: 지금까지 납입한 원금(투자) 또는 매입가(부동산). 저축(savings) 상품은
    # 원금=잔액이라 의미가 없어 nullable로 둔다.
    principal_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # 예적금(savings)만 쓴다 — 다른 유형으로 저장하면 서비스가 비운다(savings_product_service._apply_maturity).
    opened_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    maturity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    interest_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)  # 연 %, 세전
    deposit_kind: Mapped[str | None] = mapped_column(String(12), nullable=True)  # 'lump'(예금) | 'installment'(적금)
    # 연금계좌 세액공제 대상 — 'pension'(연금저축) | 'irp'(IRP·퇴직연금 본인 납입). 저축·투자 유형만(pension_credit_service)
    pension_type: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # 주택청약종합저축 — 저축 유형만, 연금과 함께 표시하지 않는다(housing_deduction_service)
    is_housing_subscription: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)
    # 부부 중 누구 소유인지 (NULL이면 공통/가구 공유). growlio에서 가져온 상품은 가져오기를 실행한
    # 사용자로 자동 설정된다 — growlio 자체가 그 사람의 Supabase JWT 기준으로 스코프되기 때문.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    # growlio(자산관리) 계좌 자동 동기화 연동 — growlio의 AssetAccount.id(UUID 문자열)
    growlio_account_id: Mapped[str | None] = mapped_column(String(36))
    auto_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)

    # 상품 1개는 최대 1개 목표의 funding source만 될 수 있다(goal_funding_sources.savings_product_id
    # unique 제약, app/models/goal_funding_source.py 참고) — 상품 목록에 연동된 목표(linked_goal_id/name)를
    # 보여 주기 위한 역참조. 목표 저장은 상품의 월 계획액을 건드리지 않는다(.claude/rules/coaching.md 참고).
    goal_funding_source: Mapped["GoalFundingSource | None"] = relationship(
        uselist=False, viewonly=True, lazy="joined"
    )

    @property
    def linked_goal_id(self) -> int | None:
        return self.goal_funding_source.goal_id if self.goal_funding_source else None

    @property
    def linked_goal_name(self) -> str | None:
        return self.goal_funding_source.goal.name if self.goal_funding_source else None

    @property
    def return_amount(self) -> Decimal | None:
        """투자/부동산 상품의 평가손익(현재 잔액 - 원금). 원금 미입력 시 계산 불가(None)."""
        if self.product_type not in ("investment", "real_estate") or self.principal_amount is None:
            return None
        return self.current_balance - self.principal_amount

    @property
    def return_rate_pct(self) -> Decimal | None:
        if self.product_type not in ("investment", "real_estate") or not self.principal_amount:
            return None
        return (self.current_balance - self.principal_amount) / self.principal_amount * 100
