def _expense(client, seeded_db, **kw):
    body = {
        "amount": "10000",
        "type": "expense",
        "category_id": seeded_db["food"].id,
        "transaction_date": "2026-08-01",
        **kw,
    }
    resp = client.post("/api/v1/transactions", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_transaction_tags_in_and_out_and_put_omission_keeps(client, seeded_db):
    tx = _expense(client, seeded_db, tags=["#여행", "병원", "여행"])
    assert [t["name"] for t in tx["tags"]] == ["병원", "여행"]

    base = {k: tx[k] for k in ("amount", "type", "transaction_date")} | {"category_id": seeded_db["food"].id}
    # 태그 칸을 모르는 옛 화면의 저장은 태그를 지우지 않는다
    resp = client.put(f"/api/v1/transactions/{tx['id']}", json=base | {"description": "메모"})
    assert [t["name"] for t in resp.json()["tags"]] == ["병원", "여행"]
    resp = client.put(f"/api/v1/transactions/{tx['id']}", json=base | {"tags": []})
    assert resp.json()["tags"] == []


def test_tag_input_limits(client, seeded_db):
    too_many = [f"t{i}" for i in range(11)]
    assert client.post("/api/v1/transactions", json={
        "amount": "1", "type": "expense", "category_id": seeded_db["food"].id, "transaction_date": "2026-08-01", "tags": too_many,
    }).status_code == 422
    assert client.post("/api/v1/transactions", json={
        "amount": "1", "type": "expense", "category_id": seeded_db["food"].id, "transaction_date": "2026-08-01", "tags": ["가" * 31],
    }).status_code == 422


def test_list_rename_merge_delete(client, seeded_db):
    tx = _expense(client, seeded_db, tags=["여행", "휴가"])
    _expense(client, seeded_db, tags=["휴가"])
    tags = {t["name"]: t for t in client.get("/api/v1/tags").json()}
    assert {n: t["transaction_count"] for n, t in tags.items()} == {"여행": 1, "휴가": 2}
    trip, vacation = tags["여행"]["id"], tags["휴가"]["id"]

    assert client.put(f"/api/v1/tags/{trip}", json={"name": "휴가"}).status_code == 409
    assert client.put(f"/api/v1/tags/{trip}", json={"name": "#"}).status_code == 400
    assert client.put(f"/api/v1/tags/{trip}", json={"name": "가" * 31}).status_code == 422
    assert client.put(f"/api/v1/tags/{trip}", json={"name": "제주"}).json() == {"id": trip, "name": "제주"}

    resp = client.post(f"/api/v1/tags/{vacation}/merge", json={"target_id": trip})
    assert resp.status_code == 200 and resp.json()["name"] == "제주"
    assert client.get("/api/v1/tags").json() == [{"id": trip, "name": "제주", "transaction_count": 2, "recurring_count": 0}]
    assert client.post(f"/api/v1/tags/{trip}/merge", json={"target_id": trip}).status_code == 400
    assert client.post(f"/api/v1/tags/{vacation}/merge", json={"target_id": trip}).status_code == 404

    assert client.delete(f"/api/v1/tags/{trip}").status_code == 204
    assert client.delete(f"/api/v1/tags/{trip}").status_code == 404
    assert client.get("/api/v1/tags").json() == []
    tx_after = client.get("/api/v1/transactions", params={"date_from": "2026-08-01", "date_to": "2026-08-31"}).json()
    assert {t["id"] for t in tx_after["items"]} >= {tx["id"]}
    assert all(t["tags"] == [] for t in tx_after["items"])


def test_linked_refund_cannot_take_other_tags(client, seeded_db):
    tx = _expense(client, seeded_db, tags=["여행"])
    refund = client.post(f"/api/v1/transactions/{tx['id']}/refund", json={"amount": "1000", "transaction_date": "2026-08-02"}).json()
    assert [t["name"] for t in refund["tags"]] == ["여행"]
    body = {"amount": "1000", "type": "expense", "category_id": seeded_db["food"].id, "transaction_date": "2026-08-02"}
    assert client.put(f"/api/v1/transactions/{refund['id']}", json=body | {"tags": ["딴것"]}).status_code == 409


def test_summary_and_tag_filter(client, seeded_db):
    tx = _expense(client, seeded_db, tags=["여행"])
    _expense(client, seeded_db, tags=["병원"], amount="5000")
    trip = next(t["id"] for t in tx["tags"])

    resp = client.get("/api/v1/tags/summary", params={"date_from": "2026-08-01", "date_to": "2026-08-31"})
    assert resp.status_code == 200
    assert [(r["name"], r["expense"], r["transaction_count"]) for r in resp.json()] == [("여행", "10000.00", 1), ("병원", "5000.00", 1)]
    assert client.get("/api/v1/tags/summary", params={"date_from": "2026-09-01"}).json() == []

    listed = client.get(
        "/api/v1/transactions", params={"date_from": "2026-08-01", "date_to": "2026-08-31", "tag_id": trip}
    ).json()
    assert [t["id"] for t in listed["items"]] == [tx["id"]]
    assert listed["totals"]["expense"] == "10000.00"


def test_assign_endpoint_adds_removes_and_validates(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from tests.factories import make_transaction

    a = make_transaction(db, user, food)
    b = make_transaction(db, user, food)

    resp = client.post("/api/v1/tags/assign", json={"transaction_ids": [a.id, b.id], "name": "#제주", "action": "add"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["updated"] == 2 and body["tag"]["name"] == "제주"

    resp = client.post("/api/v1/tags/assign", json={"transaction_ids": [a.id], "name": "제주", "action": "remove"})
    assert resp.json()["updated"] == 1

    def post(**overrides):
        payload = {"transaction_ids": [a.id], "name": "제주", "action": "add", **overrides}
        return client.post("/api/v1/tags/assign", json=payload).status_code

    assert post(transaction_ids=[]) == 422
    assert post(transaction_ids=list(range(1, 502))) == 422
    assert post(action="move") == 422
    assert post(name="#") == 400
    assert post(transaction_ids=[a.id, 99999]) == 404
    assert post(name="없음", action="remove") == 404
