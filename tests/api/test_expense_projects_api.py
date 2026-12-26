import pytest

URL = "/api/v1/expense-projects"


def _create(client):
    resp = client.post(URL, json={"name": " 결혼 준비 ", "items": [{"name": "예식장", "budget_amount": "1000000"}, {"name": "기타"}]})
    assert resp.status_code == 201
    return resp.json()


def _tx_payload(seeded_db, **extra):
    return {
        "amount": "300000", "type": "expense", "category_id": seeded_db["food"].id, "transaction_date": "2026-07-05", **extra,
    }


def test_crud_and_archive(client):
    project = _create(client)
    assert project["name"] == "결혼 준비"
    assert [p["id"] for p in client.get(URL).json()] == [project["id"]]

    items = [{"id": project["items"][0]["id"], "name": "웨딩홀", "budget_amount": ""}]
    resp = client.put(f"{URL}/{project['id']}", json={"name": "결혼", "items": items})
    assert resp.status_code == 200
    assert [i["name"] for i in resp.json()["items"]] == ["웨딩홀"]

    assert client.post(f"{URL}/{project['id']}/archive").json()["is_active"] is False
    assert client.post(f"{URL}/{project['id']}/unarchive").json()["is_active"] is True
    assert client.delete(f"{URL}/{project['id']}").status_code == 204
    assert client.get(f"{URL}/{project['id']}").status_code == 404


def test_transaction_link_assign_and_detail(client, seeded_db):
    hall, etc = _create(client)["items"]
    tx = client.post("/api/v1/transactions", json=_tx_payload(seeded_db, expense_project_item_id=hall["id"])).json()
    ref = tx["expense_project_item"]
    assert (ref["id"], ref["name"], ref["project_name"]) == (hall["id"], "예식장", "결혼 준비")

    # 칸이 없는 저장(옛 화면)은 연결을 유지하고, null은 푼다
    kept = client.put(f"/api/v1/transactions/{tx['id']}", json=_tx_payload(seeded_db)).json()
    assert kept["expense_project_item"]["id"] == hall["id"]
    cleared = client.put(f"/api/v1/transactions/{tx['id']}", json=_tx_payload(seeded_db, expense_project_item_id=None)).json()
    assert cleared["expense_project_item"] is None

    resp = client.post(f"{URL}/assign", json={"transaction_ids": [tx["id"]], "item_id": etc["id"]})
    assert resp.json() == {"updated": 1}
    detail = client.get(f"{URL}/{ref['project_id']}").json()
    assert float(detail["total_spent"]) == 300000
    assert [t["id"] for t in detail["transactions"]] == [tx["id"]]
    assert detail["owners"][0]["display_name"] == "공통"
    assert detail["foreign_totals"] == []
    assert client.delete(f"{URL}/{ref['project_id']}").status_code == 409


def test_assign_rejects_income(client, seeded_db):
    item = _create(client)["items"][0]
    income = client.post(
        "/api/v1/transactions", json={**_tx_payload(seeded_db), "type": "income", "category_id": seeded_db["salary"].id}
    ).json()
    assert client.post(f"{URL}/assign", json={"transaction_ids": [income["id"]], "item_id": item["id"]}).status_code == 400


@pytest.mark.parametrize(
    "body",
    [
        {"name": "결혼", "items": []},
        {"name": "  ", "items": [{"name": "예식장"}]},
        {"name": "결혼", "items": [{"name": "예식장"}, {"name": " 예식장 "}]},
        {"name": "결혼", "items": [{"id": 1, "name": "a"}, {"id": 1, "name": "b"}]},
        {"name": "결혼", "items": [{"name": "가" * 101}]},
        {"name": "결혼", "items": [{"name": "예식장", "budget_amount": "-1"}]},
    ],
)
def test_invalid_input_is_422(client, body):
    assert client.post(URL, json=body).status_code == 422


def test_missing_project_is_404(client):
    body = {"name": "결혼", "items": [{"name": "예식장"}]}
    assert client.put(f"{URL}/999", json=body).status_code == 404
    assert client.post(f"{URL}/999/archive").status_code == 404
    assert client.post(f"{URL}/999/unarchive").status_code == 404
    assert client.delete(f"{URL}/999").status_code == 404
