from datetime import date

import pytest

from app.dependencies import get_current_user
from app.main import app
from app.models.notification_log import NotificationLog
from tests.factories import make_transaction, make_user

BASE = "/api/v1/transactions"


@pytest.fixture()
def partner(seeded_db):
    return make_user(seeded_db["db"])


@pytest.fixture()
def tx(seeded_db):
    return make_transaction(seeded_db["db"], seeded_db["user"], seeded_db["food"], "52000", date(2026, 7, 3), description="마트")


def _as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def test_ask_answer_resolve_over_http(client, seeded_db, partner, tx, gmail_disconnected):
    me = seeded_db["user"]
    assert client.get(f"{BASE}/{tx.id}/question").json() is None

    res = client.post(f"{BASE}/{tx.id}/question", json={"body": " 이거 뭐야? "})
    assert res.status_code == 201
    question = res.json()
    assert (question["body"], question["asked_by_name"], question["answer"]) == ("이거 뭐야?", me.display_name, None)
    assert question["transaction"] == {
        "id": tx.id,
        "transaction_date": "2026-07-03",
        "type": "expense",
        "amount": "52000.00",
        "description": "마트",
        "category_name": seeded_db["food"].name,
    }
    assert client.post(f"{BASE}/{tx.id}/question", json={"body": "또"}).status_code == 409
    qid = question["id"]
    # 물은 사람은 답할 수 없다
    assert client.post(f"{BASE}/questions/{qid}/answer", json={"answer": "내가"}).status_code == 400

    _as(partner)
    res = client.post(f"{BASE}/questions/{qid}/answer", json={"answer": "장 본 거야"})
    assert res.status_code == 200
    assert (res.json()["answer"], res.json()["answered_by_name"]) == ("장 본 거야", partner.display_name)
    assert [q["id"] for q in client.get(f"{BASE}/questions").json()] == [qid]
    assert client.get(f"{BASE}/questions/{qid}").json()["answer"] == "장 본 거야"

    assert client.post(f"{BASE}/questions/{qid}/resolve").json()["resolved_at"] is not None
    assert client.get(f"{BASE}/questions").json() == []
    assert [q["id"] for q in client.get(f"{BASE}/questions", params={"open": "false"}).json()] == [qid]
    assert client.post(f"{BASE}/questions/{qid}/answer", json={"answer": "늦게"}).status_code == 409

    db = seeded_db["db"]
    assert sorted(log.notif_type for log in db.query(NotificationLog).all()) == [
        "transaction_answer",
        "transaction_question",
    ]


def test_question_validation_and_not_found(client, partner, tx):
    assert client.post(f"{BASE}/{tx.id}/question", json={"body": "   "}).status_code == 422
    assert client.post(f"{BASE}/{tx.id}/question", json={"body": "가" * 201}).status_code == 422
    assert client.post(f"{BASE}/999999/question", json={"body": "이거 뭐야?"}).status_code == 404
    assert client.get(f"{BASE}/questions/999999").status_code == 404
    assert client.post(f"{BASE}/questions/999999/answer", json={"answer": "답"}).status_code == 404
    assert client.post(f"{BASE}/questions/999999/resolve").status_code == 404


def test_ask_without_partner_is_400(client, tx):
    res = client.post(f"{BASE}/{tx.id}/question", json={"body": "이거 뭐야?"})
    assert res.status_code == 400
    assert "배우자" in res.json()["detail"]
