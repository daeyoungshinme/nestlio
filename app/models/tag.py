from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.utils.dates import now_kst

TAG_NAME_MAX = 30


class Tag(Base):
    """거래에 여러 개 붙이는 자유 태그(여행·병원처럼 카테고리를 가로지르는 묶음). 거래를 저장할 때 이름으로 만들고
    (`tag_service.resolve_tags`), 이름 바꾸기·합치기·삭제는 설정에서 한다. 지출 묶음과 달리 예산·항목이 없다."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(TAG_NAME_MAX))
    # 같은 태그 판정용 — `tag_service.name_key`(대소문자 무시). "Trip"과 "trip"이 두 태그로 갈라지지 않게
    name_key: Mapped[str] = mapped_column(String(TAG_NAME_MAX), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_kst, server_default=func.now())


# 거래 ↔ 태그. 어느 쪽을 지워도 연결만 사라진다(CASCADE). 태그로 거르는 조회가 있어 tag_id에 인덱스를 둔다
# (transaction_id는 복합 PK 앞자리라 따로 두지 않는다).
transaction_tags = Table(
    "transaction_tags",
    Base.metadata,
    Column("transaction_id", ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


# 반복거래 ↔ 태그. 자동 생성 거래에 같은 태그를 붙인다(`recurring_service.generate_due_transactions`).
recurring_expense_tags = Table(
    "recurring_expense_tags",
    Base.metadata,
    Column("recurring_expense_id", ForeignKey("recurring_expenses.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)
