def test_create_and_list_loans(client, seeded_db):
    user = seeded_db["user"]
    resp = client.post(
        "/api/v1/loans",
        json={
            "name": "전세자금대출",
            "balance": "50000000",
            "monthly_payment": "300000",
            "owner_user_id": str(user.id),
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "전세자금대출"
    assert body["owner_user_id"] == str(user.id)

    list_resp = client.get("/api/v1/loans")
    assert list_resp.status_code == 200
    assert any(loan["id"] == body["id"] for loan in list_resp.json())


def test_update_loan_404_when_missing(client):
    resp = client.put(
        "/api/v1/loans/99999",
        json={
            "name": "x",
            "balance": "0",
            "monthly_payment": "0",
            "origination_year_month": None,
            "term_months": None,
            "interest_rate": None,
            "repayment_method": None,
        },
    )
    assert resp.status_code == 404


def test_deactivate_loan_excludes_it_from_default_list(client):
    create_resp = client.post(
        "/api/v1/loans", json={"name": "마이너스통장", "balance": "1000000", "monthly_payment": "0"}
    )
    loan_id = create_resp.json()["id"]

    resp = client.post(f"/api/v1/loans/{loan_id}/deactivate")
    assert resp.status_code == 204

    list_resp = client.get("/api/v1/loans")
    assert all(loan["id"] != loan_id for loan in list_resp.json())


def test_deactivate_loan_404_when_missing(client):
    assert client.post("/api/v1/loans/99999/deactivate").status_code == 404


def test_create_loan_with_unknown_owner_is_400(client):
    resp = client.post(
        "/api/v1/loans",
        json={"name": "전세대출", "balance": "0", "monthly_payment": "0",
              "owner_user_id": "00000000-0000-0000-0000-000000000001"},
    )
    assert resp.status_code == 400


def test_loan_projection(client):
    loan = client.post(
        "/api/v1/loans",
        json={"name": "신용대출", "balance": "10000000", "monthly_payment": "1000000", "interest_rate": "6"},
    ).json()
    url = f"/api/v1/loans/{loan['id']}/projection"

    plain = client.get(url).json()
    assert plain["unavailable_reason"] is None
    assert plain["base"]["months"] == 11 and plain["with_extra"] is None

    faster = client.get(url, params={"extra_monthly": "1000000"}).json()["with_extra"]
    assert faster["months"] == 6 and faster["months_saved"] == 5

    assert client.get("/api/v1/loans/99999/projection").status_code == 404
    assert client.get(url, params={"extra_monthly": "-1"}).status_code == 422


def test_loan_projection_reports_missing_fields(client):
    loan = client.post("/api/v1/loans", json={"name": "전세대출", "balance": "10000000", "repayment_method": "bullet"}).json()
    body = client.get(f"/api/v1/loans/{loan['id']}/projection").json()
    assert body["unavailable_reason"] == "missing_fields"
    assert body["missing_fields"] == ["interest_rate", "origination_year_month", "term_months"]
    assert body["base"] is None


def test_link_past_repayments_count_toward_housing_deduction(client, seeded_db):
    """지난 상환을 연결하면 잔액은 그대로이고 연말정산 전세대출 상환액에 잡힌다."""
    user_id = str(seeded_db["user"].id)
    loan = client.post(
        "/api/v1/loans",
        json={"name": "전세대출", "balance": "50000000", "owner_user_id": user_id, "is_jeonse": True},
    ).json()
    tx = client.post(
        "/api/v1/transactions",
        json={"type": "expense", "category_id": seeded_db["rent"].id, "amount": "300000", "transaction_date": "2025-05-05"},
    ).json()
    url = f"/api/v1/loans/{loan['id']}/link-past"
    assert client.post(url, json={"transaction_ids": [tx["id"]]}).json() == {"updated": 1}
    assert client.get("/api/v1/loans").json()[0]["balance"] == loan["balance"]
    body = client.get("/api/v1/dashboard/housing-deduction", params={"year": 2025}).json()
    assert float(body["people"][0]["jeonse_repaid"]) == 300000
    assert client.post(url, json={"transaction_ids": []}).status_code == 422
    assert client.post("/api/v1/loans/99999/link-past", json={"transaction_ids": [tx["id"]]}).status_code == 404


def test_loan_term_and_grace_must_make_sense(client):
    """0·음수 기간, 대출기간 이상인 거치 기간은 저장하지 않는다 — 상환 전망이 "대출기간을 넣어 주세요"로 헷갈리게 보인다."""
    base = {"name": "주택담보대출", "balance": "100000000", "monthly_payment": "0", "repayment_method": "grace_period"}
    for bad in ({"term_months": 0}, {"term_months": -12}, {"term_months": 601}, {"grace_months": -1}):
        assert client.post("/api/v1/loans", json={**base, **bad}).status_code == 422, bad
    resp = client.post("/api/v1/loans", json={**base, "term_months": 360, "grace_months": 360})
    assert resp.status_code == 422
    assert "거치 기간은 대출기간보다 짧아야" in resp.text

    created = client.post("/api/v1/loans", json={**base, "term_months": 360, "grace_months": 12})
    assert created.status_code == 201
    update = {**base, "origination_year_month": None, "interest_rate": None, "term_months": 12, "grace_months": 12}
    assert client.put(f"/api/v1/loans/{created.json()['id']}", json=update).status_code == 422
    # 거치식이 아니면 거치 기간은 쓰지 않으므로 대출기간과 견주지 않는다(옛 화면이 남긴 값).
    other = {**update, "repayment_method": "equal_payment"}
    assert client.put(f"/api/v1/loans/{created.json()['id']}", json=other).status_code == 200


def test_loan_term_max_matches_projection_limit():
    from app.schemas.loan import LOAN_TERM_MAX_MONTHS
    from app.services.loan_projection_service import MAX_MONTHS

    assert LOAN_TERM_MAX_MONTHS == MAX_MONTHS
