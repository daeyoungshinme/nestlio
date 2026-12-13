import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, false, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst


class Loan(Base):
    __tablename__ = "loans"
    # growlio 계좌 하나는 활성 행 하나에만 연결한다 — 같은 계좌가 둘이면 잔액이 순자산에 두 번 잡히고 입출금도
    # 두 번 나간다. 가져오기 연타·동시 요청은 서비스의 사전 검사를 둘 다 통과하므로 DB가 마지막으로 막는다.
    __table_args__ = (
        Index(
            "uq_loans_active_growlio_account_id",
            "growlio_account_id",
            unique=True,
            postgresql_where=text("is_active AND growlio_account_id IS NOT NULL"),
            sqlite_where=text("is_active AND growlio_account_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    monthly_payment: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    origination_year_month: Mapped[str | None] = mapped_column(String(7), nullable=True)  # 'YYYY-MM'
    term_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 거치식에서 이자만 내는 개월 수(대출기간에 포함)
    grace_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interest_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    repayment_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # 전세·월세 보증금 대출 — 갚은 원리금이 소득공제 대상(housing_deduction_service)
    is_jeonse: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)
    # 부부 중 누구 소유인지 (NULL이면 공통/가구 공유). growlio 부동산 담보대출로 가져온 경우
    # 짝이 되는 부동산 자산과 동일한 소유자로 자동 설정된다.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    # growlio(자산관리) 부동산 담보대출 자동 동기화 연동 — growlio의 AssetAccount.id(UUID 문자열).
    # SavingsProduct와 동일한 값을 공유해 부동산 자산과 짝을 맞춘다(app/services/real_estate_service.py).
    growlio_account_id: Mapped[str | None] = mapped_column(String(36))
    auto_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
