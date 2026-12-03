from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils.dates import now_kst


class ExpenseProject(Base):
    """지출 묶음 — 결혼 준비처럼 여러 달·여러 카테고리에 걸친 지출을 모아 보는 축. 카테고리·월 집계와 무관하다.
    거래는 묶음이 아니라 항목(`ExpenseProjectItem`)을 가리키고, 총예산은 항목 예산의 합이다(저장하지 않음)."""

    __tablename__ = "expense_projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # False = 보관(새로 연결 불가)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now(), onupdate=now_kst)

    # lazy 로딩 유지 — 거래 목록이 item → project를 조인하므로 여기가 selectin이면 거래 조회마다 쿼리가 하나 더 나간다.
    items: Mapped[list["ExpenseProjectItem"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ExpenseProjectItem.sort_order, ExpenseProjectItem.id",
    )


class ExpenseProjectItem(Base):
    """묶음의 세부 항목(예식장·신혼여행 등)과 그 예산. 같은 묶음 안 이름 중복은 입력 스키마가 막는다 — DB 유니크를 두면
    이름을 서로 맞바꾸거나 지우고 같은 이름으로 다시 만드는 정상 저장이 flush 순서 때문에 실패한다."""

    __tablename__ = "expense_project_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("expense_projects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    budget_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    project: Mapped["ExpenseProject"] = relationship(back_populates="items", lazy="joined")

    @property
    def project_name(self) -> str:
        return self.project.name
