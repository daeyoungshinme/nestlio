import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Account(Base):
    __tablename__ = "accounts"
    # growlio 계좌 하나는 활성 행 하나에만 연결한다 — 같은 계좌가 둘이면 잔액이 순자산에 두 번 잡히고 입출금도
    # 두 번 나간다. 가져오기 연타·동시 요청은 서비스의 사전 검사를 둘 다 통과하므로 DB가 마지막으로 막는다.
    __table_args__ = (
        Index(
            "uq_accounts_active_growlio_account_id",
            "growlio_account_id",
            unique=True,
            postgresql_where=text("is_active AND growlio_account_id IS NOT NULL"),
            sqlite_where=text("is_active AND growlio_account_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    account_type: Mapped[str] = mapped_column(String(10))  # 'bank' | 'cash' (예전 'card'는 cards 테이블로 옮김)
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # 부부 중 누구 소유인지 (NULL이면 공통/가구 공유). growlio에서 가져온 계좌는 가져오기를 실행한
    # 사용자로 자동 설정된다 — growlio 자체가 그 사람의 Supabase JWT 기준으로 스코프되기 때문.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    # 부부 통장 구성에서의 용도(app/constants/account_roles.py) — NULL이면 미지정.
    role: Mapped[str | None] = mapped_column(String(20))

    # growlio(자산관리) 은행 계좌 가져오기 연동 — growlio의 AssetAccount.id(UUID 문자열).
    # SavingsProduct와 달리 주기적/자동 동기화(auto_sync)는 하지 않는다: 계좌 잔액은 가계부 거래
    # 내역으로 파생되는 값이라(app/services/account_service.py::current_balance) growlio 값을
    # 그대로 덮어쓰면 거래 기반 잔액과 충돌한다. 대신 사용자가 명시적으로 누르는 수동 동기화
    # (account_service.sync_account)는 이미 반영된 거래 순증감액만큼 initial_balance를 역산해
    # 재조정하는 방식으로 지원한다 — update_account의 "현재 잔액 직접 입력" 역산 로직과 동일하다.
    growlio_account_id: Mapped[str | None] = mapped_column(String(36))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 사람이 실제 잔액을 적어 맞춘 마지막 시각(만들 때·계좌 폼·"잔액 맞추기"). growlio 동기화는 last_synced_at에 남는다.
    balance_checked_at: Mapped[datetime | None] = mapped_column(DateTime)
