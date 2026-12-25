"""거래 확인 요청 — 배우자에게 거래 하나를 묻고 답하기(`transaction_question_service`)."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.transaction import Transaction
from app.models.transaction_question import TransactionQuestion
from app.models.user import User
from app.schemas.common import DbIntPath
from app.schemas.transaction_question import (
    TransactionAnswerIn,
    TransactionQuestionIn,
    TransactionQuestionOut,
)
from app.services import transaction_question_service
from app.utils.dates import now_kst

router = APIRouter(prefix="/transactions", tags=["transaction-questions"])

_NOT_FOUND = "질문을 찾을 수 없어요."


def _out(question: TransactionQuestion, tx: Transaction | None) -> dict:
    return {
        "id": question.id,
        "transaction_id": question.transaction_id,
        "asked_by_id": question.asked_by_id,
        "asked_by_name": question.asked_by.display_name,
        "body": question.body,
        "answer": question.answer,
        "answered_by_id": question.answered_by_id,
        "answered_by_name": question.answered_by.display_name if question.answered_by else None,
        "created_at": question.created_at,
        "answered_at": question.answered_at,
        "resolved_at": question.resolved_at,
        "transaction": None
        if tx is None
        else {
            "id": tx.id,
            "transaction_date": tx.transaction_date,
            "type": tx.type,
            "amount": tx.amount,
            "description": tx.description,
            "category_name": tx.category.name,
        },
    }


def _one(db: Session, question: TransactionQuestion) -> dict:
    return _out(question, db.get(Transaction, question.transaction_id))


@router.get("/questions", response_model=list[TransactionQuestionOut])
def list_questions(
    open_only: bool = Query(True, alias="open"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """질문 목록(최근 것부터). 기본은 해결 전인 것만 — 화면이 묻는 사람으로 "내가 답할 것"을 가른다."""
    questions = transaction_question_service.list_questions(db, open_only=open_only)
    txs = transaction_question_service.transactions_by_id(db, questions)
    return [_out(q, txs.get(q.transaction_id)) for q in questions]


@router.get("/questions/{question_id}", response_model=TransactionQuestionOut)
def get_question(question_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    question = transaction_question_service.get(db, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return _one(db, question)


@router.post("/questions/{question_id}/answer", response_model=TransactionQuestionOut)
def answer_question(
    question_id: DbIntPath,
    payload: TransactionAnswerIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """답하기(묻지 않은 사람만, 해결 전이면 고쳐 답할 수 있다) — 물은 사람에게 알린다."""
    now = now_kst()
    question = transaction_question_service.answer(db, question_id, payload.answer, current_user, now=now)
    if question is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    transaction_question_service.notify_answered(db, question, current_user, now=now, background_tasks=background_tasks)
    return _one(db, question)


@router.post("/questions/{question_id}/resolve", response_model=TransactionQuestionOut)
def resolve_question(question_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """해결했어요 — 누구나. 이미 해결했으면 그대로."""
    question = transaction_question_service.resolve(db, question_id, now=now_kst())
    if question is None:
        raise HTTPException(status_code=404, detail=_NOT_FOUND)
    return _one(db, question)


@router.get("/{tx_id}/question", response_model=TransactionQuestionOut | None)
def transaction_question(tx_id: DbIntPath, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """그 거래의 열린 질문, 없으면 가장 최근에 해결한 질문(없으면 null)."""
    question = transaction_question_service.get_for_transaction(db, tx_id)
    return None if question is None else _one(db, question)


@router.post("/{tx_id}/question", response_model=TransactionQuestionOut, status_code=status.HTTP_201_CREATED)
def ask_question(
    tx_id: DbIntPath,
    payload: TransactionQuestionIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """거래에 질문 달기 — 배우자에게 알림함·메일로 알린다. 이미 답을 기다리는 질문이 있으면 409."""
    now = now_kst()
    question = transaction_question_service.ask(db, tx_id, payload.body, current_user, now=now)
    if question is None:
        raise HTTPException(status_code=404, detail="거래를 찾을 수 없어요.")
    transaction_question_service.notify_asked(db, question, current_user, now=now, background_tasks=background_tasks)
    return _one(db, question)
