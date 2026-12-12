from datetime import timedelta

from app.utils.dates import today_kst

BASE = {"name": "예금", "current_balance": "10000000", "monthly_saving_amount": "0", "product_type": "savings"}


def test_maturity_round_trip_and_list(client):
    today = today_kst()
    payload = {
        **BASE,
        "opened_on": (today - timedelta(days=200)).isoformat(),
        "maturity_date": (today + timedelta(days=10)).isoformat(),
        "interest_rate": "3.5",
        "deposit_kind": "lump",
    }
    created = client.post("/api/v1/savings-products", json=payload)
    assert created.status_code == 201
    body = created.json()
    assert (body["maturity_date"], body["interest_rate"], body["deposit_kind"]) == (payload["maturity_date"], "3.50", "lump")

    [row] = client.get("/api/v1/savings-products/maturity").json()
    assert (row["product_id"], row["days_left"]) == (body["id"], 10)
    assert float(row["estimate"]["total_after_tax"]) > 10_000_000

    cleared = client.put(f"/api/v1/savings-products/{body['id']}", json={**BASE, "maturity_date": None})
    assert cleared.status_code == 200 and cleared.json()["maturity_date"] is None
    assert client.get("/api/v1/savings-products/maturity").json() == []


def test_maturity_must_be_after_opening_and_rate_in_range(client):
    bad_order = {**BASE, "opened_on": "2027-03-15", "maturity_date": "2027-03-15"}
    assert client.post("/api/v1/savings-products", json=bad_order).status_code == 422
    assert client.post("/api/v1/savings-products", json={**BASE, "interest_rate": "100"}).status_code == 422
    assert client.post("/api/v1/savings-products", json={**BASE, "interest_rate": "-1"}).status_code == 422
