import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, false, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.combined_goal_member import CombinedGoalMember
from app.models.goal_funding_source import GoalFundingSource
from app.models.goal_monthly_target import GoalMonthlyTarget
from app.utils.dates import now_kst


class FinancialGoal(Base):
    """`kind`가 `"goal"`(기본, 장기 재무목표)이면 사실상 모든 필드가 재무목표 용도로 쓰이고,
    `"challenge"`(단기 부부 챌린지, 옛 Challenge 모델 흡수)이면 required_amount/manual_current_amount/
    target_date가 각각 목표금액/진행금액/종료일로 쓰이며 description·start_date·status·
    completed_at·created_by_id가 추가로 채워진다. `"net_worth"`(부부 자산증식 목표)는 가구 순자산 전체
    (net_worth_service.compute_current)가 진행금액이고 월 계획은 저축·투자 상품 월 계획 합이라 연동 자금원·
    월별 목표·수동 진행금액을 쓰지 않는다 — 가구당 하나만 둔다(goal_service.NetWorthGoalExistsError). `"combined"`(부부
    통합 목표)는 구성(combined_members: nestlio 장기 목표 + 부부 각자의 growlio 투자목표)의 합이 목표금액·진행금액·월
    계획이다 — required_amount는 구성이 바뀔 때마다 재계산해 저장한다(combined_goal_service.recompute_required). 가구당 하나."""

    __tablename__ = "financial_goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), default="goal")  # 'goal' | 'challenge' | 'net_worth' | 'combined'
    priority: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    target_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 나이 기반(target_age) 입력의 보완 — 부부 공동 목표에서 "나이"는 누구 기준인지 모호하고
    # 매번 현재 나이를 재입력해야 계산되던 방식을, 오늘 날짜 기준 결정론적 계산으로 대체한다
    # (app/services/goal_progress_service.py::to_out 참고). target_age와 공존하며 둘 다 선택 입력이다.
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    required_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0)
    monthly_saving_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    # 부부가 기대하는 연 투자수익률(%) — 있으면 복리 ETA(goal_progress_service.compute_eta_with_return)를 함께 보여준다.
    # growlio 투자목표의 goal_annual_return_pct로 미리 채울 수 있다.
    expected_annual_return_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    # 실제 컬럼명은 그대로 current_amount(하위호환) — 연동된 저축상품(funding_sources)이 하나라도
    # 있으면 이 수동 입력값 대신 연동 상품들의 잔액 합이 진행률 계산에 쓰인다. 아래 current_amount 참고.
    manual_current_amount: Mapped[Decimal] = mapped_column("current_amount", Numeric(14, 2), default=0)
    # kind="net_worth"만: True면 진행금액에서 부동산과 그 짝 담보대출을 뺀다(growlio 투자자산 기준과 같음,
    # real_estate_service.real_estate_net). 다른 kind는 항상 False.
    exclude_real_estate: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # 아래 4개는 kind="challenge"일 때만 채워진다 (일반 목표에서는 미사용).
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="active")  # 'active' | 'succeeded'
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    # kind="challenge"만: "amount"(돈 모으기, 기본) | "no_spend_days"(무지출 챌린지 — 기간 중 생활비를 안 쓴 날 수가
    # target_days에 닿으면 성공, 금액 칸은 쓰지 않는다; goal_progress_service.is_no_spend). 다른 kind는 항상 "amount".
    challenge_metric: Mapped[str] = mapped_column(String(20), default="amount", server_default="amount")
    target_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 진행금액이 목표금액에 처음 닿은 날(모든 kind). 한 번 채우면 진행금액이 다시 내려가도 지우지 않는다 —
    # "언제 이뤘나"는 기록이다(goal_service.record_achievement, 20:00 안전망과 저장 직후 마일스톤 확인이 채운다).
    achieved_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # 보관한 시각 — 보관된 목표는 홈·저축 페이스·목록 기본 보기에서 빠진다(goal/challenge만, goal_service.archive_goal).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)

    # 컬렉션 두 개를 모두 joined로 걸면 목표당 (funding_sources × monthly_targets) 행이 곱으로
    # 불어나므로 selectin(컬렉션별 IN 쿼리 1회)으로 로드한다.
    funding_sources: Mapped[list["GoalFundingSource"]] = relationship(
        lazy="selectin", order_by="GoalFundingSource.id", cascade="all, delete-orphan"
    )
    monthly_targets: Mapped[list["GoalMonthlyTarget"]] = relationship(
        lazy="selectin", order_by="GoalMonthlyTarget.year_month", cascade="all, delete-orphan"
    )
    # kind="combined"의 구성(nestlio 장기 목표 또는 한 사람의 growlio 목표). 다른 kind는 비어 있다.
    combined_members: Mapped[list["CombinedGoalMember"]] = relationship(
        foreign_keys=[CombinedGoalMember.combined_goal_id],
        lazy="selectin",
        order_by="CombinedGoalMember.id",
        cascade="all, delete-orphan",
    )

    # current_amount/progress_pct는 연동된 계좌 잔액이 거래내역 기반 파생값이라 DB 세션 없이는
    # 계산할 수 없다 — app/services/goal_service.py의 compute_current_amount/compute_progress_pct 참고.
