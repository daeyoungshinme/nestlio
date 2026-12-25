import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.models.transaction_question import QUESTION_MAX_LENGTH

# 앞뒤 공백을 떼고 한 글자 이상 — String(200) 컬럼에 그대로 저장된다.
QuestionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=QUESTION_MAX_LENGTH)]


class TransactionQuestionIn(BaseModel):
    body: QuestionText


class TransactionAnswerIn(BaseModel):
    answer: QuestionText


class TransactionQuestionTxOut(BaseModel):
    """질문이 달린 거래 요약 — 목록에서 거래를 따로 읽지 않게. 환불은 음수 금액 그대로."""

    id: int
    transaction_date: date
    type: str
    amount: Decimal
    description: str | None
    category_name: str


class TransactionQuestionOut(BaseModel):
    id: int
    transaction_id: int
    asked_by_id: uuid.UUID
    asked_by_name: str
    body: str
    answer: str | None
    answered_by_id: uuid.UUID | None
    answered_by_name: str | None
    created_at: datetime
    answered_at: datetime | None
    resolved_at: datetime | None
    # 거래가 그 사이 지워졌으면 null(질문은 CASCADE로 함께 사라지지만 같은 요청 안의 경합 대비)
    transaction: TransactionQuestionTxOut | None
