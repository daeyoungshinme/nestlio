from datetime import date

from app.models.transaction import Transaction
from tests.factories import make_transaction, make_user

BASE = "/api/v1/gifts"


def _payload(**overrides):
    body = {
        "direction": "received",
        "person_name": " 김철수 ",
        "relation": " ",
        "event_kind": "wedding",
        "event_date": "2026-05-09",
        "amount": "100000",
    }
    body.update(overrides)
    return body


def test_create_list_people_history_update_delete(client, seeded_db):
    db = seeded_db["db"]
    partner = make_user(db)
    res = client.post(BASE, json=_payload(side_user_id=str(partner.id)))
    assert res.status_code == 201
    gift = res.json()
    assert (gift["person_name"], gift["relation"], gift["amount"], gift["transaction_id"]) == ("김철수", None, "100000.00", None)
    assert gift["side_user_id"] == str(partner.id)

    res = client.post(BASE, json=_payload(direction="given", amount="50000", event_date="2026-09-01", record_transaction=True))
    given = res.json()
    assert res.status_code == 201 and given["transaction_id"] is not None
    assert db.get(Transaction, given["transaction_id"]).category_id == seeded_db["events"].id

    assert [g["direction"] for g in client.get(BASE).json()] == ["given", "received"]
    assert [g["direction"] for g in client.get(BASE, params={"direction": "received"}).json()] == ["received"]
    people = client.get(f"{BASE}/people").json()
    assert people == [
        {
            "name": "김철수",
            "relation": None,
            "given_total": "50000.00",
            "received_total": "100000.00",
            "given_count": 1,
            "received_count": 1,
            "balance": "50000.00",
            "last_event_date": "2026-09-01",
        }
    ]
    history = client.get(f"{BASE}/history", params={"name": "김철수"}).json()
    assert [r["id"] for r in history["records"]] == [given["id"], gift["id"]]

    # transaction_id를 생략하면 연결을 그대로 둔다
    res = client.put(f"{BASE}/{given['id']}", json=_payload(direction="given", amount="60000", memo="봉투"))
    assert res.status_code == 200
    assert (res.json()["amount"], res.json()["memo"], res.json()["transaction_id"]) == ("60000.00", "봉투", given["transaction_id"])
    res = client.put(f"{BASE}/{given['id']}", json=_payload(direction="given", transaction_id=None))
    assert res.json()["transaction_id"] is None

    assert client.delete(f"{BASE}/{gift['id']}").status_code == 204
    assert client.delete(f"{BASE}/{gift['id']}").status_code == 404
    assert client.put(f"{BASE}/{gift['id']}", json=_payload()).status_code == 404


def test_link_conflicts_and_rules(client, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    tx = make_transaction(db, user, seeded_db["events"], "100000", date(2026, 5, 9))
    assert client.post(BASE, json=_payload(direction="given", transaction_id=tx.id)).status_code == 201
    res = client.post(BASE, json=_payload(direction="given", person_name="이영희", transaction_id=tx.id))
    assert res.status_code == 409
    assert client.post(BASE, json=_payload(transaction_id=tx.id)).status_code == 400


def test_validation_messages_are_korean(client):
    res = client.post(BASE, json=_payload(person_name="  ", amount="0", event_kind="party"))
    assert res.status_code == 422
    messages = " ".join(d["msg"] for d in res.json()["detail"])
    assert "이름" in messages and "금액" in messages and "행사" in messages
    assert client.get(f"{BASE}/history", params={"name": ""}).status_code == 422


def _bulk(rows, **overrides):
    body = {"event_kind": "wedding", "event_date": "2026-10-03", "rows": rows}
    body.update(overrides)
    return body


def test_bulk_creates_received_rows(client):
    res = client.post(
        f"{BASE}/bulk",
        json=_bulk([{"person_name": "김철수", "amount": "100000", "relation": "대학 친구"}, {"person_name": "이영희", "amount": "50000"}]),
    )
    assert res.status_code == 201
    assert res.json() == {"created": 2, "total_amount": "150000"}
    gifts = client.get(BASE).json()
    assert {(g["person_name"], g["direction"], g["amount"]) for g in gifts} == {
        ("김철수", "received", "100000.00"),
        ("이영희", "received", "50000.00"),
    }


def test_bulk_rejects_whole_list_with_row_number(client):
    res = client.post(f"{BASE}/bulk", json=_bulk([{"person_name": "김철수", "amount": "100000"}, {"person_name": "이영희", "amount": "0"}]))
    assert res.status_code == 422
    assert res.json()["detail"][0]["msg"] == "2번째 줄 금액: 0보다 크게 적어 주세요."
    assert client.get(BASE).json() == []


def test_bulk_row_limits(client):
    assert client.post(f"{BASE}/bulk", json=_bulk([])).status_code == 422
    too_many = [{"person_name": f"손님{i}", "amount": "10000"} for i in range(501)]
    assert client.post(f"{BASE}/bulk", json=_bulk(too_many)).status_code == 422


def test_pending_events_lists_gift_events_not_yet_in_the_ledger(client, frozen_today):
    # frozen_today = 2026-07-15
    for name, day in [("김민준", "2026-07-14"), ("이서연", "2026-07-12")]:
        assert (
            client.post(
                "/api/v1/events",
                json={
                    "title": f"{name} 결혼식",
                    "start_at": f"{day}T12:00:00",
                    "gift_person_name": name,
                    "gift_event_kind": "wedding",
                },
            ).status_code
            == 201
        )
    assert client.post("/api/v1/gifts", json=_payload(person_name="이서연", direction="given", event_date="2026-07-12")).status_code == 201

    rows = client.get("/api/v1/gifts/pending-events").json()

    assert [(r["person_name"], r["date"], r["event_kind"], r["given_total"]) for r in rows] == [
        ("김민준", "2026-07-14", "wedding", "0")
    ]


def test_pending_event_dismiss_and_undo(client, frozen_today):
    event_id = client.post(
        "/api/v1/events",
        json={
            "title": "김민준 결혼식",
            "start_at": "2026-07-14T12:00:00",
            "gift_person_name": "김민준",
            "gift_event_kind": "wedding",
        },
    ).json()["id"]

    assert client.post(f"{BASE}/pending-events/{event_id}/dismiss").status_code == 204
    assert client.get(f"{BASE}/pending-events").json() == []

    assert client.delete(f"{BASE}/pending-events/{event_id}/dismiss").status_code == 204
    assert [r["event_id"] for r in client.get(f"{BASE}/pending-events").json()] == [event_id]


def test_pending_event_dismiss_404_for_plain_or_missing_events(client):
    plain_id = client.post("/api/v1/events", json={"title": "병원", "start_at": "2026-07-14T10:00:00"}).json()["id"]

    for event_id in (plain_id, 999_999):
        res = client.post(f"{BASE}/pending-events/{event_id}/dismiss")
        assert res.status_code == 404
        assert res.json()["detail"] == "경조사 일정을 찾을 수 없어요."
        assert client.delete(f"{BASE}/pending-events/{event_id}/dismiss").status_code == 404
