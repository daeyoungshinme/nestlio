"""거래 확인 요청 — 가계부의 거래 하나를 두고 배우자에게 묻고("이거 뭐야?", "공통으로 할까?") 답을 받는다.

열린 질문(해결 전)은 거래당 하나다. 묻는 사람이 아닌 사람(두 사람 가구라 곧 배우자)만 답하고, 해결은 누구나 한다.
답을 받은 뒤에도 해결 전이면 다시 답할 수 있다(마지막 답이 남는다). 거래를 지우면 질문도 사라지고(FK CASCADE),
휴지통에서 거래를 되살려도 질문은 돌아오지 않는다.

알림: 묻거나 답하면 상대에게 알림함(`transaction_question`·`transaction_answer`) + 메일을 보낸다 — 토글은
`transaction_question` 하나. 저장 뒤 라우터가 `notify_*`를 부르고, 알림 실패는 저장을 막지 않는다(예외를 던지지 않음)."""

import logging
from datetime import datetime

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import ConflictError, InvalidInputError
from app.models.transaction import Transaction
from app.models.transaction_question import TransactionQuestion
from app.models.user import User
from app.services import (
    email_messages,
    notification_log_service,
    notification_service,
    notification_settings_service,
    user_service,
)

logger = logging.getLogger(__name__)

NOTIF_PREF = "transaction_question"
NOTIF_ASKED = "transaction_question"
NOTIF_ANSWERED = "transaction_answer"
RELATED_TYPE = "transaction_question"
LIST_LIMIT = 100


class NoPartnerToAskError(InvalidInputError):
    def __init__(self) -> None:
        super().__init__("물어볼 배우자가 없어요. 배우자가 가구에 함께 있을 때 물어볼 수 있어요.")


class OpenQuestionExistsError(ConflictError):
    def __init__(self) -> None:
        super().__init__("이 내역에는 이미 답을 기다리는 질문이 있어요.")


class AskerCannotAnswerError(InvalidInputError):
    def __init__(self) -> None:
        super().__init__("물어본 사람은 답할 수 없어요. 배우자가 답해요.")


class QuestionResolvedError(ConflictError):
    def __init__(self) -> None:
        super().__init__("이미 해결한 질문이에요.")


def _lock_transaction(db: Session, tx_id: int) -> bool:
    """거래 행을 잠그고 있는지 답한다 — 같은 거래에 두 사람이 동시에 물어도 열린 질문이 하나만 생기게."""
    return db.execute(select(Transaction.id).where(Transaction.id == tx_id).with_for_update()).first() is not None


def _lock_question(db: Session, question_id: int) -> TransactionQuestion | None:
    # 엔티티째 잠그면 lazy="joined"(answered_by — nullable이라 outer join)가 FOR UPDATE에 끼어 Postgres가 거부한다.
    found = db.execute(
        select(TransactionQuestion.id).where(TransactionQuestion.id == question_id).with_for_update()
    ).first()
    return db.get(TransactionQuestion, question_id) if found else None


def _open_question(db: Session, tx_id: int) -> TransactionQuestion | None:
    return (
        db.query(TransactionQuestion)
        .filter(TransactionQuestion.transaction_id == tx_id, TransactionQuestion.resolved_at.is_(None))
        .first()
    )


def get(db: Session, question_id: int) -> TransactionQuestion | None:
    return db.get(TransactionQuestion, question_id)


def get_for_transaction(db: Session, tx_id: int) -> TransactionQuestion | None:
    """그 거래의 열린 질문, 없으면 가장 최근에 해결한 질문(없으면 None)."""
    return (
        db.query(TransactionQuestion)
        .filter(TransactionQuestion.transaction_id == tx_id)
        .order_by(TransactionQuestion.resolved_at.isnot(None), TransactionQuestion.id.desc())
        .first()
    )


def ask(db: Session, tx_id: int, body: str, asker: User, *, now: datetime) -> TransactionQuestion | None:
    """거래에 질문을 단다. 거래가 없으면 None(404), 배우자가 없으면 400, 이미 열린 질문이 있으면 409."""
    if not any(u.id != asker.id for u in user_service.list_users(db)):
        raise NoPartnerToAskError()
    if not _lock_transaction(db, tx_id):
        return None
    if _open_question(db, tx_id) is not None:
        raise OpenQuestionExistsError()
    question = TransactionQuestion(transaction_id=tx_id, asked_by_id=asker.id, body=body.strip(), created_at=now)
    db.add(question)
    db.commit()
    db.refresh(question)
    return question


def answer(db: Session, question_id: int, text: str, user: User, *, now: datetime) -> TransactionQuestion | None:
    """답하기(해결 전이면 다시 답해 고칠 수 있다). 묻는 사람이면 400, 이미 해결했으면 409."""
    question = _lock_question(db, question_id)
    if question is None:
        return None
    if question.asked_by_id == user.id:
        raise AskerCannotAnswerError()
    if question.resolved_at is not None:
        raise QuestionResolvedError()
    question.answer = text.strip()
    question.answered_by_id = user.id
    question.answered_at = now
    db.commit()
    db.refresh(question)
    return question


def resolve(db: Session, question_id: int, *, now: datetime) -> TransactionQuestion | None:
    """해결했어요 — 누구나. 이미 해결했으면 그대로 돌려준다."""
    question = _lock_question(db, question_id)
    if question is None:
        return None
    if question.resolved_at is None:
        question.resolved_at = now
        db.commit()
        db.refresh(question)
    return question


def list_questions(db: Session, *, open_only: bool = True) -> list[TransactionQuestion]:
    """질문 목록, 최근 것부터(열린 것만이 기본). 해결한 질문은 최근 `LIST_LIMIT`개까지."""
    query = db.query(TransactionQuestion)
    if open_only:
        query = query.filter(TransactionQuestion.resolved_at.is_(None))
    return query.order_by(TransactionQuestion.id.desc()).limit(LIST_LIMIT).all()


def transactions_by_id(db: Session, questions: list[TransactionQuestion]) -> dict[int, Transaction]:
    """목록 응답에 실을 거래 요약 — 질문마다 거래를 읽지 않게 한 번에."""
    ids = {q.transaction_id for q in questions}
    if not ids:
        return {}
    return {tx.id: tx for tx in db.query(Transaction).filter(Transaction.id.in_(ids)).all()}


def _notify(
    db: Session,
    question: TransactionQuestion,
    actor: User,
    *,
    notif_type: str,
    inbox_text: str,
    subject: str,
    body: str,
    now: datetime,
    background_tasks: BackgroundTasks | None,
) -> None:
    """알림함 + 메일(행동한 사람 빼고). 설정 조회가 실패하면 꺼져 있을 수도 있으니 보내지 않는다(할일 알림과 같은 규칙).
    인앱 기록이 실패해도 메일은 시도한다."""
    try:
        if not notification_settings_service.is_enabled(db, NOTIF_PREF):
            return
    except Exception:
        logger.exception("거래 질문 알림 설정 조회 실패 (질문은 정상 저장됨): question_id=%s", question.id)
        return
    try:
        notification_log_service.log_event(
            db,
            notif_type=notif_type,
            related_type=RELATED_TYPE,
            related_id=question.id,
            detail=inbox_text,
            actor_id=actor.id,
            now=now,
        )
    except Exception:
        logger.exception("거래 질문 인앱 알림 기록 실패 (질문은 정상 저장됨): question_id=%s", question.id)
    try:
        notification_service.queue_email_best_effort(
            db,
            subject,
            body,
            to=notification_settings_service.recipients_excluding(db, actor.id),
            background_tasks=background_tasks,
            today=now.date(),
        )
    except Exception:
        logger.exception("거래 질문 알림 이메일 처리 실패 (질문은 정상 저장됨): question_id=%s", question.id)


def _transaction(db: Session, question: TransactionQuestion) -> Transaction | None:
    return db.get(Transaction, question.transaction_id)


def notify_asked(
    db: Session, question: TransactionQuestion, actor: User, *, now: datetime, background_tasks: BackgroundTasks | None
) -> None:
    tx = _transaction(db, question)
    if tx is None:
        return
    link = email_messages.transaction_question_link(settings.app_base_url, question.id)
    subject, body = email_messages.transaction_question_message(actor.display_name, tx, question.body, link)
    _notify(
        db,
        question,
        actor,
        notif_type=NOTIF_ASKED,
        inbox_text=f"{actor.display_name}님이 물어봤어요: {question.body} — {email_messages.transaction_line(tx)}",
        subject=subject,
        body=body,
        now=now,
        background_tasks=background_tasks,
    )


def notify_answered(
    db: Session, question: TransactionQuestion, actor: User, *, now: datetime, background_tasks: BackgroundTasks | None
) -> None:
    tx = _transaction(db, question)
    if tx is None or question.answer is None:
        return
    link = email_messages.transaction_question_link(settings.app_base_url, question.id)
    subject, body = email_messages.transaction_answer_message(actor.display_name, tx, question.body, question.answer, link)
    _notify(
        db,
        question,
        actor,
        notif_type=NOTIF_ANSWERED,
        inbox_text=f"{actor.display_name}님이 답했어요: {question.answer} — {email_messages.transaction_line(tx)}",
        subject=subject,
        body=body,
        now=now,
        background_tasks=background_tasks,
    )
