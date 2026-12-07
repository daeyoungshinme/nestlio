from decimal import Decimal

from app.services import cashflow_plan_service


def test_get_account_structure_returns_distribution_and_slots(client, seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    cashflow_plan_service.upsert_item(db, None, "income", user.id, "월급", Decimal("3000000"), 0, "2026-08", user.id)
    cashflow_plan_service.upsert_item(db, None, "fixed", None, "월세", Decimal("800000"), 0, "2026-08", user.id)

    resp = client.get("/api/v1/account-structure", params={"year_month": "2026-08"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["basis"] == "plan"
    assert Decimal(body["members"][0]["fixed"]) == Decimal("800000")
    assert {s["role"] for s in body["slots"]} == {"salary", "allowance", "fixed", "living"}


def test_get_account_structure_defaults_to_this_month(client, frozen_today):
    resp = client.get("/api/v1/account-structure")

    assert resp.status_code == 200
    assert resp.json()["year_month"] == "2026-07"


def test_get_account_structure_rejects_bad_month(client):
    assert client.get("/api/v1/account-structure", params={"year_month": "2026-13"}).status_code == 422
