def _expense(client, seeded_db, **kw):
    body = {
        "amount": "10000",
        "type": "expense",
        "category_id": seeded_db["food"].id,
        "transaction_date": "2026-08-01",
        "owner_user_id": str(seeded_db["user"].id),
        **kw,
    }
    resp = client.post("/api/v1/transactions", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _list(client):
    resp = client.get("/api/v1/transactions", params={"date_from": "2026-08-01", "date_to": "2026-08-31"})
    return {tx["id"]: tx for tx in resp.json()["items"]}


def test_owner_omitted_keeps_and_null_means_shared(client, seeded_db):
    ids = [_expense(client, seeded_db)["id"] for _ in range(2)]

    resp = client.post("/api/v1/transactions/bulk-edit", json={"transaction_ids": ids, "category_id": seeded_db["rent"].id})
    assert (resp.status_code, resp.json()) == (200, {"updated": 2})
    rows = _list(client)
    assert {rows[i]["category"]["name"] for i in ids} == {"주거비"}
    assert {rows[i]["owner_user_id"] for i in ids} == {str(seeded_db["user"].id)}

    resp = client.post("/api/v1/transactions/bulk-edit", json={"transaction_ids": ids[:1], "owner_user_id": None})
    assert resp.json() == {"updated": 1}
    rows = _list(client)
    assert [rows[i]["owner_user_id"] for i in ids] == [None, str(seeded_db["user"].id)]


def test_input_errors(client, seeded_db):
    tx_id = _expense(client, seeded_db)["id"]
    url = "/api/v1/transactions/bulk-edit"
    category = seeded_db["rent"].id

    assert client.post(url, json={"transaction_ids": [tx_id]}).status_code == 422  # 바꿀 칸이 없다
    assert client.post(url, json={"transaction_ids": [tx_id], "card_id": 1, "account_id": 1}).status_code == 422
    assert client.post(url, json={"transaction_ids": [], "category_id": category}).status_code == 422
    assert client.post(url, json={"transaction_ids": list(range(1, 502)), "category_id": category}).status_code == 422
    assert client.post(url, json={"transaction_ids": [tx_id, 99999], "category_id": category}).status_code == 404
    income = client.post(url, json={"transaction_ids": [tx_id], "category_id": seeded_db["salary"].id})
    assert income.status_code == 400
