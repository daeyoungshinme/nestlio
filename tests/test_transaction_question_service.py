from datetime import date, datetime
from unittest.mock import patch

import pytest

from app.models.notification_log import NotificationLog
from app.models.transaction_question import TransactionQuestion
from app.services import (
    email_messages,
    notification_settings_service,
    transaction_question_service,
    transaction_service,
)
from tests.factories import make_transaction, make_user

NOW = datetime(2026, 7, 15, 12, 0)
LATER = datetime(2026, 7, 15, 13, 0)


@pytest.fixture()
def household(seeded_db):
    db = seeded_db["db"]
    partner = make_user(db)
    tx = make_transaction(db, seeded_db["user"], seeded_db["food"], "52000", date(2026, 7, 3), description="마트")
    return db, seeded_db["user"], partner, tx


def test_ask_answer_resolve_flow(household):
    db, me, partner, tx = household
    question = transaction_question_service.ask(db, tx.id, "  이거 뭐야?  ", me, now=NOW)
    assert (question.body, question.asked_by_id, question.resolved_at) == ("이거 뭐야?", me.id, None)

    answered = transaction_question_service.answer(db, question.id, "장 본 거야", partner, now=LATER)
    assert (answered.answer, answered.answered_by_id, answered.answered_at) == ("장 본 거야", partner.id, LATER)
    # 해결 전이면 고쳐 답할 수 있다
    assert transaction_question_service.answer(db, question.id, "마트 장보기", partner, now=LATER).answer == "마트 장보기"

    resolved = transaction_question_service.resolve(db, question.id, now=LATER)
    assert resolved.resolved_at == LATER
    # 다시 해결해도 처음 시각 그대로
    assert transaction_question_service.resolve(db, question.id, now=datetime(2026, 7, 16)).resolved_at == LATER
    with pytest.raises(transaction_question_service.QuestionResolvedError):
        transaction_question_service.answer(db, question.id, "늦은 답", partner, now=LATER)

    # 해결 뒤에는 새로 물을 수 있다 — 거래별 조회는 열린 질문 먼저
    again = transaction_question_service.ask(db, tx.id, "공통으로 할까?", partner, now=LATER)
    assert transaction_question_service.get_for_transaction(db, tx.id).id == again.id
    assert [q.id for q in transaction_question_service.list_questions(db)] == [again.id]
    assert [q.id for q in transaction_question_service.list_questions(db, open_only=False)] == [again.id, question.id]


def test_ask_rules(seeded_db, household):
    db, me, partner, tx = household
    assert transaction_question_service.ask(db, 999999, "이거 뭐야?", me, now=NOW) is None
    transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)
    with pytest.raises(transaction_question_service.OpenQuestionExistsError):
        transaction_question_service.ask(db, tx.id, "또 물어요", partner, now=NOW)


def test_ask_needs_partner(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    tx = make_transaction(db, me, seeded_db["food"], "1000")
    with pytest.raises(transaction_question_service.NoPartnerToAskError):
        transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)


def test_asker_cannot_answer(household):
    db, me, _partner, tx = household
    question = transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)
    with pytest.raises(transaction_question_service.AskerCannotAnswerError):
        transaction_question_service.answer(db, question.id, "내가 답함", me, now=NOW)
    assert transaction_question_service.answer(db, 999999, "답", me, now=NOW) is None
    assert transaction_question_service.resolve(db, 999999, now=NOW) is None


def test_deleting_transaction_removes_question(household):
    db, me, _partner, tx = household
    transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)
    transaction_service.delete_transaction(db, tx.id, caller_id=me.id)
    db.expire_all()
    assert db.query(TransactionQuestion).count() == 0


def test_notify_logs_inbox_and_mails_partner(household, gmail_connected):
    db, me, partner, tx = household
    question = transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)
    with patch("app.services.notification_service.gmail_service.send_email") as send:
        transaction_question_service.notify_asked(db, question, me, now=NOW, background_tasks=None)
        question = transaction_question_service.answer(db, question.id, "장 본 거야", partner, now=LATER)
        transaction_question_service.notify_answered(db, question, partner, now=LATER, background_tasks=None)

    logs = db.query(NotificationLog).order_by(NotificationLog.id).all()
    assert [(log.notif_type, log.related_type, log.related_id) for log in logs] == [
        ("transaction_question", "transaction_question", question.id),
        ("transaction_answer", "transaction_question", question.id),
    ]
    assert logs[0].detail == f"{me.display_name}님이 물어봤어요: 이거 뭐야? — 7/3 마트 52,000원"
    sent = [(c.args[0], c.kwargs.get("to")) for c in send.call_args_list]
    assert [to for _, to in sent] == [[partner.email], [me.email]]
    assert sent[0][0] == f"[Nestlio] {me.display_name}님이 물어봤어요: 이거 뭐야?"
    assert sent[1][0] == f"[Nestlio] {partner.display_name}님이 답했어요: 장 본 거야"


def test_notify_respects_toggle(household, gmail_connected):
    db, me, _partner, tx = household
    notification_settings_service.set_prefs(db, {"transaction_question": False}, me.id)
    question = transaction_question_service.ask(db, tx.id, "이거 뭐야?", me, now=NOW)
    with patch("app.services.notification_service.gmail_service.send_email") as send:
        transaction_question_service.notify_asked(db, question, me, now=NOW, background_tasks=None)
    assert db.query(NotificationLog).count() == 0
    send.assert_not_called()


def test_messages_use_question_link():
    assert email_messages.transaction_question_link("https://x.app/", 7) == "https://x.app/transactions?question=7"
