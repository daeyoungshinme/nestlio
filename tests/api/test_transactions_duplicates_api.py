from datetime import date

from tests.factories import make_transaction


def test_list_dismiss_and_errors(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    day = date(2026, 7, 10)
    a = make_transaction(db, user, food, "12000", day, description="점심")
    b = make_transaction(db, user, food, "12000", day, description="김밥천국", source="import")

    body = client.get("/api/v1/transactions/duplicates").json()
    assert body["total"] == 1
    [pair] = body["pairs"]
    assert (pair["reason"], pair["first"]["id"], pair["second"]["source"]) == ("imported", a.id, "import")

    url = "/api/v1/transactions/duplicates/dismiss"
    assert client.post(url, json={"first_id": a.id, "second_id": a.id}).status_code == 400
    assert client.post(url, json={"first_id": a.id, "second_id": 99999}).status_code == 404
    assert client.post(url, json={"first_id": a.id, "second_id": b.id}).status_code == 204
    assert client.get("/api/v1/transactions/duplicates").json() == {"pairs": [], "total": 0}
