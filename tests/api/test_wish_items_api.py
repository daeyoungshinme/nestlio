from app.models.financial_goal import FinancialGoal
from app.models.notification_log import NotificationLog
from app.models.transaction import Transaction
from app.services import wish_item_service
from tests.factories import make_user

BASE = "/api/v1/wish-items"


def _payload(**overrides):
    body = {"name": " 로봇청소기 ", "price": "700000", "priority": "high", "url": " ", "memo": "할인 때"}
    body.update(overrides)
    return body


def test_create_list_update_delete(client, seeded_db):
    make_user(seeded_db["db"])
    res = client.post(BASE, json=_payload())
    assert res.status_code == 201
    item = res.json()
    assert (item["name"], item["price"], item["priority"], item["url"], item["status"], item["votes"]) == (
        "로봇청소기",
        "700000.00",
        "high",
        None,
        "open",
        [],
    )
    # 배우자 알림함에 남는다
    log = seeded_db["db"].query(NotificationLog).filter(NotificationLog.notif_type == "wish_item").one()
    assert log.related_id == item["id"]

    listing = client.get(BASE).json()
    assert [i["id"] for i in listing["open"]] == [item["id"]]
    assert (listing["bought"], listing["dropped"], listing["open_total"]) == ([], [], "700000.00")

    res = client.put(f"{BASE}/{item['id']}", json=_payload(name="청소기", url="https://shop.example.com/1"))
    assert res.status_code == 200 and res.json()["url"] == "https://shop.example.com/1"
    assert client.put(f"{BASE}/99999", json=_payload()).status_code == 404

    assert client.delete(f"{BASE}/{item['id']}").status_code == 204
    assert client.delete(f"{BASE}/{item['id']}").status_code == 404


def test_input_validation_is_korean(client):
    res = client.post(BASE, json=_payload(url="javascript:alert(1)"))
    assert res.status_code == 422
    assert "링크는 http:// 또는 https://로 시작해야 해요." in res.json()["detail"][0]["msg"]
    res = client.post(BASE, json=_payload(price="0"))
    assert res.status_code == 422 and res.json()["detail"][0]["msg"].startswith("가격")
    assert client.post(BASE, json=_payload(priority="urgent")).status_code == 422


def test_vote_on_own_item_is_400_and_partner_vote_round_trip(client, seeded_db):
    db = seeded_db["db"]
    item = client.post(BASE, json=_payload()).json()
    res = client.post(f"{BASE}/{item['id']}/vote", json={"vote": "like"})
    assert res.status_code == 400 and res.json()["detail"] == "직접 올린 물건에는 의견을 남기지 않아요."

    partner = make_user(db)
    other = wish_item_service.create_item(
        db, name="소파", price=1200000, priority="normal", url=None, memo=None, created_by=partner.id
    )
    res = client.post(f"{BASE}/{other.id}/vote", json={"vote": "rethink"})
    assert res.status_code == 200
    assert [(v["user_id"], v["vote"]) for v in res.json()["votes"]] == [(str(seeded_db["user"].id), "rethink")]
    assert client.post(f"{BASE}/99999/vote", json={"vote": "like"}).status_code == 404


def test_buy_records_expense_then_state_conflicts(client, seeded_db):
    db = seeded_db["db"]
    item = client.post(BASE, json=_payload()).json()
    body = {"amount": "650000", "bought_at": "2026-12-20", "category_id": seeded_db["food"].id}

    res = client.post(f"{BASE}/{item['id']}/buy", json=body)
    assert res.status_code == 200
    bought = res.json()
    assert (bought["status"], bought["bought_at"]) == ("bought", "2026-12-20")
    tx = db.get(Transaction, bought["transaction_id"])
    assert (tx.amount, tx.description, tx.category_id) == (650000, "로봇청소기", seeded_db["food"].id)

    res = client.post(f"{BASE}/{item['id']}/buy", json=body)
    assert res.status_code == 409 and res.json()["detail"] == "이미 산 물건이에요."
    assert client.post(f"{BASE}/{item['id']}/drop").status_code == 409
    assert client.post(f"{BASE}/{item['id']}/goal").status_code == 409
    assert client.get(BASE).json()["bought"][0]["id"] == item["id"]


def test_buy_without_category_is_400(client, seeded_db):
    item = client.post(BASE, json=_payload()).json()
    res = client.post(f"{BASE}/{item['id']}/buy", json={"amount": "650000", "bought_at": "2026-12-20"})
    assert res.status_code == 400 and res.json()["detail"] == "가계부에 적을 카테고리를 골라 주세요."
    res = client.post(
        f"{BASE}/{item['id']}/buy", json={"amount": "650000", "bought_at": "2026-12-20", "record_transaction": False}
    )
    assert res.status_code == 200 and res.json()["transaction_id"] is None


def test_drop_reopen_and_make_goal(client, seeded_db):
    item = client.post(BASE, json=_payload(name="새 차", price="30000000")).json()
    assert client.post(f"{BASE}/{item['id']}/drop").json()["status"] == "dropped"
    res = client.post(f"{BASE}/{item['id']}/reopen")
    assert res.status_code == 200 and res.json()["status"] == "open"
    assert client.post(f"{BASE}/{item['id']}/reopen").status_code == 409

    res = client.post(f"{BASE}/{item['id']}/goal")
    assert res.status_code == 200
    goal_id = res.json()["goal_id"]
    goal = seeded_db["db"].get(FinancialGoal, goal_id)
    assert (goal.name, goal.required_amount, goal.kind) == ("새 차", 30000000, "goal")
    res = client.post(f"{BASE}/{item['id']}/goal")
    assert res.status_code == 409 and res.json()["detail"] == "이미 목표로 만든 물건이에요."
    assert client.post(f"{BASE}/99999/goal").status_code == 404
