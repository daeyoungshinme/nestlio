from decimal import Decimal

import pytest


def test_create_list_deactivate_recurring(client, seeded_db, frozen_today):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "넷플릭스",
            "category_id": food.id,
            "amount": "17000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
        },
    )
    assert resp.status_code == 201
    recurring_id = resp.json()["id"]

    list_resp = client.get("/api/v1/recurring")
    assert any(item["id"] == recurring_id for item in list_resp.json()["items"])

    deactivate_resp = client.post(f"/api/v1/recurring/{recurring_id}/deactivate")
    assert deactivate_resp.status_code == 204

    list_resp2 = client.get("/api/v1/recurring")
    assert all(item["id"] != recurring_id for item in list_resp2.json()["items"])


def test_deactivate_then_reactivate_recurring(client, seeded_db, frozen_today):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "넷플릭스",
            "category_id": food.id,
            "amount": "17000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
        },
    )
    recurring_id = resp.json()["id"]

    client.post(f"/api/v1/recurring/{recurring_id}/deactivate")

    # deactivated items disappear from the default (active-only) list...
    assert all(item["id"] != recurring_id for item in client.get("/api/v1/recurring").json()["items"])
    # ...but are still visible with include_inactive=true, so the UI can offer to undo it.
    inactive_list = client.get("/api/v1/recurring", params={"include_inactive": "true"}).json()["items"]
    assert any(item["id"] == recurring_id and item["is_active"] is False for item in inactive_list)

    reactivate_resp = client.post(f"/api/v1/recurring/{recurring_id}/reactivate")
    assert reactivate_resp.status_code == 200
    assert reactivate_resp.json()["is_active"] is True

    assert any(item["id"] == recurring_id for item in client.get("/api/v1/recurring").json()["items"])


def test_reactivate_recurring_not_found_returns_404(client, seeded_db):
    resp = client.post("/api/v1/recurring/99999/reactivate")
    assert resp.status_code == 404


def test_update_recurring(client, seeded_db):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "넷플릭스",
            "category_id": food.id,
            "amount": "17000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
        },
    )
    recurring_id = resp.json()["id"]

    update_resp = client.put(f"/api/v1/recurring/{recurring_id}", json={"amount": "19000", "frequency": "yearly"})

    assert update_resp.status_code == 200
    body = update_resp.json()
    assert Decimal(body["amount"]) == Decimal("19000")
    assert body["frequency"] == "yearly"
    assert body["name"] == "넷플릭스"


def test_update_recurring_not_found_returns_404(client, seeded_db):
    resp = client.put("/api/v1/recurring/99999", json={"amount": "1000"})
    assert resp.status_code == 404


def test_create_recurring_defaults_to_expense_type(client, seeded_db):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "넷플릭스",
            "category_id": food.id,
            "amount": "17000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["type"] == "expense"
    assert resp.json()["days_of_month"] is None


def test_create_recurring_income_with_multiple_days_of_month(client, seeded_db):
    salary = seeded_db["salary"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "월급",
            "category_id": salary.id,
            "amount": "3000000",
            "type": "income",
            "frequency": "monthly",
            "start_date": "2026-07-01",
            "days_of_month": [5, 25],
            "backfill": True,  # 시작일부터 — 오늘 날짜와 무관하게 첫 지정일을 본다
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["type"] == "income"
    assert body["days_of_month"] == [5, 25]
    assert body["next_due_date"] == "2026-07-05"


@pytest.mark.parametrize("days", [[5, 35], [0], [], [5, 5]], ids=["over-31", "zero", "empty", "duplicate"])
def test_create_recurring_rejects_invalid_days_of_month(client, seeded_db, days):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "잘못된 규칙",
            "category_id": food.id,
            "amount": "1000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
            "days_of_month": days,
        },
    )
    assert resp.status_code == 422


def test_recurring_savings_product_round_trip(client, seeded_db):
    from app.models.category import Category
    from app.models.savings_product import SavingsProduct

    db = seeded_db["db"]
    savings = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(name="적금", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add_all([savings, product])
    db.commit()

    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "적금",
            "category_id": savings.id,
            "amount": "500000",
            "frequency": "monthly",
            "start_date": "2026-07-05",
            "savings_product_id": product.id,
        },
    )
    assert resp.status_code == 201
    assert resp.json()["savings_product_id"] == product.id

    bad = client.put(f"/api/v1/recurring/{resp.json()['id']}", json={"category_id": seeded_db["food"].id})
    assert bad.status_code == 400


def test_update_recurring_rejects_explicit_null_for_required_fields(client, seeded_db):
    created = client.post(
        "/api/v1/recurring",
        json={"name": "넷플릭스", "category_id": seeded_db["food"].id, "amount": "17000",
              "frequency": "monthly", "start_date": "2026-07-01"},
    ).json()
    for field in ("name", "amount", "start_date", "frequency", "reminder_days_before"):
        resp = client.put(f"/api/v1/recurring/{created['id']}", json={field: None})
        assert resp.status_code == 422, field
    # 종료일은 비울 수 있다
    assert client.put(f"/api/v1/recurring/{created['id']}", json={"end_date": None}).status_code == 200


def test_clearing_days_of_month_falls_back_to_start_date_day(client, seeded_db):
    created = client.post(
        "/api/v1/recurring",
        json={"name": "용돈", "category_id": seeded_db["food"].id, "amount": "100000",
              "frequency": "monthly", "start_date": "2026-07-25", "days_of_month": [5, 25]},
    ).json()
    resp = client.put(f"/api/v1/recurring/{created['id']}", json={"days_of_month": None})
    assert resp.status_code == 200
    assert resp.json()["day_of_month"] == 25


def test_recurring_payment_fields_round_trip(client, seeded_db, frozen_today):
    from app.services import account_service, card_service

    db = seeded_db["db"]
    account = account_service.create_account(db, name="생활비", account_type="checking", initial_balance=Decimal("0"))
    card = card_service.create_card(db, name="체크카드", card_type="debit", payment_account_id=account.id)
    user_id = str(seeded_db["user"].id)
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "통신비",
            "category_id": seeded_db["rent"].id,
            "amount": "55000",
            "frequency": "monthly",
            "start_date": "2026-07-25",
            "card_id": card.id,
            "owner_user_id": user_id,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert (body["card_id"], body["account_id"], body["payment_method"], body["owner_user_id"]) == (
        card.id,
        account.id,
        "debit_card",
        user_id,
    )

    # null로 카드·쓴 사람을 비우고 결제수단만 남길 수 있다
    resp = client.put(
        f"/api/v1/recurring/{body['id']}",
        json={"card_id": None, "account_id": None, "owner_user_id": None, "payment_method": "transfer"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert (body["card_id"], body["account_id"], body["owner_user_id"], body["payment_method"]) == (
        None,
        None,
        None,
        "transfer",
    )

    resp = client.put(f"/api/v1/recurring/{body['id']}", json={"payment_method": "bitcoin"})
    assert resp.status_code == 422


def test_skip_next_api(client, seeded_db, frozen_today):
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "통신비",
            "category_id": seeded_db["rent"].id,
            "amount": "55000",
            "frequency": "monthly",
            "start_date": "2026-07-25",
        },
    )
    recurring_id = resp.json()["id"]

    resp = client.post(f"/api/v1/recurring/{recurring_id}/skip-next", json={"due_date": "2026-07-25"})
    assert resp.status_code == 200 and resp.json()["next_due_date"] == "2026-08-25"
    resp = client.post(f"/api/v1/recurring/{recurring_id}/skip-next", json={"due_date": "2026-07-25"})
    assert resp.status_code == 409
    resp = client.post("/api/v1/recurring/999/skip-next", json={"due_date": "2026-07-25"})
    assert resp.status_code == 404

    listed = client.get("/api/v1/recurring").json()["items"][0]
    assert listed["skipped_due_date"] == "2026-07-25"
    resp = client.post(f"/api/v1/recurring/{recurring_id}/unskip", json={"due_date": "2026-07-25"})
    assert resp.status_code == 200
    assert resp.json()["next_due_date"] == "2026-07-25" and resp.json()["skipped_due_date"] is None
    resp = client.post(f"/api/v1/recurring/{recurring_id}/unskip", json={"due_date": "2026-07-25"})
    assert resp.status_code == 409
    resp = client.post("/api/v1/recurring/999/unskip", json={"due_date": "2026-07-25"})
    assert resp.status_code == 404


def test_recurring_tags_in_and_out_and_put_omission_keeps(client, seeded_db, frozen_today):
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "넷플릭스",
            "category_id": seeded_db["food"].id,
            "amount": "17000",
            "frequency": "monthly",
            "start_date": "2026-07-01",
            "tags": ["구독", "#여가"],
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert [t["name"] for t in body["tags"]] == ["구독", "여가"]

    kept = client.put(f"/api/v1/recurring/{body['id']}", json={"amount": "18000"})
    assert [t["name"] for t in kept.json()["tags"]] == ["구독", "여가"]
    cleared = client.put(f"/api/v1/recurring/{body['id']}", json={"tags": []})
    assert cleared.json()["tags"] == []

    too_many = client.put(f"/api/v1/recurring/{body['id']}", json={"tags": [f"t{i}" for i in range(11)]})
    assert too_many.status_code == 422


def test_amount_varies_round_trip_and_omitted_keeps_it(client, seeded_db, frozen_today):
    body = {
        "name": "관리비", "category_id": seeded_db["rent"].id, "amount": "200000",
        "frequency": "monthly", "start_date": "2026-07-01",
    }
    assert client.post("/api/v1/recurring", json=body).json()["amount_varies"] is False
    created = client.post("/api/v1/recurring", json={**body, "amount_varies": True}).json()
    assert created["amount_varies"] is True

    url = f"/api/v1/recurring/{created['id']}"
    assert client.put(url, json={"amount": "210000"}).json()["amount_varies"] is True
    assert client.put(url, json={"amount_varies": False}).json()["amount_varies"] is False
    assert client.put(url, json={"amount_varies": None}).status_code == 422


def test_record_early_api(client, seeded_db, frozen_today):
    body = {"name": "월세", "category_id": seeded_db["rent"].id, "amount": "800000", "frequency": "monthly", "start_date": "2026-07-20"}
    recurring_id = client.post("/api/v1/recurring", json=body).json()["id"]
    url = f"/api/v1/recurring/{recurring_id}/record"
    payload = {"due_date": "2026-07-20", "amount": "800000", "transaction_date": "2026-07-14"}

    assert client.post(url, json={**payload, "transaction_date": "2026-07-16"}).status_code == 400  # 오늘은 7/15
    resp = client.post(url, json=payload)
    assert resp.status_code == 201 and resp.json()["transaction_date"] == "2026-07-14"
    assert client.post(url, json=payload).status_code == 409
    assert client.post("/api/v1/recurring/999/record", json=payload).status_code == 404


def test_create_with_a_past_start_date_backfills_only_when_asked(client, seeded_db, frozen_today):
    rent = seeded_db["rent"]
    body = {"name": "월세", "category_id": rent.id, "amount": "800000", "frequency": "monthly", "start_date": "2026-03-25"}

    resp = client.post("/api/v1/recurring", json=body)
    assert resp.status_code == 201
    assert resp.json()["next_due_date"] == "2026-07-25"  # 오늘(7/15) 이후 첫 회차부터

    resp = client.post("/api/v1/recurring", json={**body, "backfill": True})
    assert resp.json()["next_due_date"] == "2026-03-25"  # 지난 회차도 적는다

    resp = client.post("/api/v1/recurring", json={**body, "end_date": "2026-06-30"})
    assert resp.status_code == 400


def test_api_create_and_update_holiday_rule(client, seeded_db, frozen_today):
    resp = client.post(
        "/api/v1/recurring",
        json={
            "name": "관리비",
            "category_id": seeded_db["rent"].id,
            "amount": "200000",
            "frequency": "monthly",
            "start_date": "2026-08-15",
            "holiday_rule": "next",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert (body["holiday_rule"], body["next_due_date"], body["next_post_date"]) == ("next", "2026-08-15", "2026-08-18")

    updated = client.put(f"/api/v1/recurring/{body['id']}", json={"holiday_rule": "prev"})
    assert (updated.json()["holiday_rule"], updated.json()["next_post_date"]) == ("prev", "2026-08-14")

    assert client.put(f"/api/v1/recurring/{body['id']}", json={"holiday_rule": None}).status_code == 422
    assert client.put(f"/api/v1/recurring/{body['id']}", json={"holiday_rule": "later"}).status_code == 422
