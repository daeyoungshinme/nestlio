from decimal import Decimal

import pytest


def test_get_growlio_goal_settings_returns_501_when_not_configured(client, seeded_db):
    """GROWLIO_API_BASE_URL 미설정(GrowlioNotConfiguredError)이면 app.main의 전역 핸들러가
    501로 매핑한다 — growlio_client.fetch_investment_goal을 직접 patch해서, 이 개발 환경의
    실제 .env GROWLIO_API_BASE_URL 값과 무관하게 그 상황을 재현한다."""
    from unittest.mock import patch

    from app.services.growlio_client import GrowlioNotConfiguredError


    with patch(
        "app.services.goal_service.growlio_client.fetch_investment_goal",
        side_effect=GrowlioNotConfiguredError("growlio 연동이 설정되지 않았습니다."),
    ):
        resp = client.get("/api/v1/financial-goals/growlio-goal")

    assert resp.status_code == 501


def test_create_and_list_goal(client, seeded_db):
    resp = client.post(
        "/api/v1/financial-goals",
        json={"priority": 1, "name": "내집마련", "required_amount": "100000000", "monthly_saving_amount": "500000"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["kind"] == "goal"
    assert body["name"] == "내집마련"

    list_resp = client.get("/api/v1/financial-goals")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_update_goal_not_found(client, seeded_db):
    resp = client.put(
        "/api/v1/financial-goals/999",
        json={"priority": 1, "name": "x", "target_age": None, "required_amount": "1", "monthly_saving_amount": "0"},
    )
    assert resp.status_code == 404


def test_create_and_list_challenge(client, seeded_db, frozen_today):
    # effective_status는 엔드포인트가 오늘(today_kst)과 target_date를 비교해 계산한다 — frozen_today로 오늘을 고정한다.
    from datetime import timedelta

    today = frozen_today
    resp = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "challenge",
            "name": "외식비 줄이기",
            "description": "이번 달 외식비 30만원 이하로",
            "required_amount": "300000",
            "start_date": today.replace(day=1).isoformat(),
            "target_date": (today + timedelta(days=30)).isoformat(),
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["kind"] == "challenge"
    assert body["status"] == "active"
    assert body["effective_status"] == "active"

    list_resp = client.get("/api/v1/financial-goals")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_challenge_period_cannot_end_before_start(client, seeded_db):
    payload = {"kind": "challenge", "name": "외식비 줄이기", "required_amount": "300000",
               "start_date": "2026-08-10", "target_date": "2026-08-01"}
    resp = client.post("/api/v1/financial-goals", json=payload)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["msg"] == "종료일은 시작일보다 앞설 수 없어요."

    created = client.post("/api/v1/financial-goals", json={**payload, "target_date": "2026-08-10"})
    assert created.status_code == 201  # 하루짜리 챌린지는 된다
    update = {"priority": 1, "name": "외식비 줄이기", "target_age": None, "required_amount": "300000",
              "monthly_saving_amount": "0", "start_date": "2026-08-10", "target_date": "2026-08-09"}
    assert client.put(f"/api/v1/financial-goals/{created.json()['id']}", json=update).status_code == 422


def test_no_spend_challenge_round_trip(client, seeded_db, frozen_today):
    # frozen_today = 2026-07-15 — 7/1부터 어제(7/14)까지 14일, 기록은 7/1 하나(고정비)뿐이라 모두 무지출
    from tests.factories import make_transaction

    make_transaction(seeded_db["db"], seeded_db["user"], seeded_db["rent"], "500000", frozen_today.replace(day=1))
    payload = {"kind": "challenge", "name": "무지출 챌린지", "challenge_metric": "no_spend_days", "target_days": 20,
               "start_date": "2026-07-01", "target_date": "2026-07-31"}
    resp = client.post("/api/v1/financial-goals", json=payload)
    assert resp.status_code == 201
    body = resp.json()
    assert (body["challenge_metric"], body["target_days"], body["current_days"]) == ("no_spend_days", 20, 14)
    assert float(body["progress_pct"]) == 70
    assert body["required_amount"] == "0.00"

    # 목표 날 수 범위와 기간보다 긴 날 수
    assert client.post("/api/v1/financial-goals", json={**payload, "target_days": 0}).status_code == 422
    too_long = client.post("/api/v1/financial-goals", json={**payload, "target_days": 40})
    assert too_long.status_code == 400
    assert too_long.json()["detail"] == "목표 날 수는 챌린지 기간(31일)보다 길 수 없어요."

    update = {"priority": 1, "name": "무지출 챌린지", "target_age": None, "required_amount": "0",
              "monthly_saving_amount": "0", "start_date": "2026-07-01", "target_date": "2026-07-31", "target_days": 10}
    updated = client.put(f"/api/v1/financial-goals/{body['id']}", json=update).json()
    assert (updated["target_days"], updated["status"]) == (10, "succeeded")


def test_cap_challenge_round_trip(client, seeded_db, frozen_today):
    # frozen_today = 2026-07-15 — 7월 식비 상한 10만원에 7/3 식비 3만원, 고정비는 세지 않는다
    from tests.factories import make_transaction

    db, user = seeded_db["db"], seeded_db["user"]
    make_transaction(db, user, seeded_db["food"], "30000", frozen_today.replace(day=3))
    make_transaction(db, user, seeded_db["rent"], "500000", frozen_today.replace(day=1))
    payload = {"kind": "challenge", "name": "식비 줄이기", "challenge_metric": "category_cap",
               "required_amount": "100000", "category_ids": [seeded_db["food"].id],
               "start_date": "2026-07-01", "target_date": "2026-07-31"}
    resp = client.post("/api/v1/financial-goals", json=payload)
    assert resp.status_code == 201
    body = resp.json()
    assert (body["challenge_metric"], body["category_ids"], body["effective_status"]) == (
        "category_cap", [seeded_db["food"].id], "active",
    )
    assert (body["current_amount"], body["remaining_amount"]) == ("30000.00", "70000.00")
    assert float(body["progress_pct"]) == 30

    income = client.post("/api/v1/financial-goals", json={**payload, "category_ids": [seeded_db["salary"].id]})
    assert income.status_code == 400
    assert income.json()["detail"] == "'급여'은(는) 지출 카테고리가 아니라 상한을 정할 수 없어요."
    too_many = client.post("/api/v1/financial-goals", json={**payload, "category_ids": list(range(1, 22))})
    assert too_many.status_code == 422
    assert too_many.json()["detail"][0]["msg"].startswith("카테고리: ")

    # 상한을 낮추면 바로 넘었어요, 카테고리를 생략하면 그대로
    update = {"priority": 1, "name": "식비 줄이기", "target_age": None, "required_amount": "20000",
              "monthly_saving_amount": "0", "start_date": "2026-07-01", "target_date": "2026-07-31"}
    updated = client.put(f"/api/v1/financial-goals/{body['id']}", json=update).json()
    assert (updated["effective_status"], updated["category_ids"], updated["status"]) == (
        "exceeded", [seeded_db["food"].id], "active",
    )


def test_update_challenge_progress_reaching_target_succeeds(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "challenge",
            "name": "외식비 줄이기",
            "required_amount": "300000",
            "start_date": "2026-08-01",
            "target_date": "2026-08-31",
        },
    ).json()

    resp = client.put(
        f"/api/v1/financial-goals/{created['id']}",
        json={
            "priority": 1,
            "name": "외식비 줄이기",
            "target_age": None,
            "required_amount": "300000",
            "monthly_saving_amount": "0",
            "current_amount": "300000",
            "start_date": "2026-08-01",
            "target_date": "2026-08-31",
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "succeeded"
    assert body["progress_pct"] == "100"


def test_create_goal_with_monthly_targets_keeps_required_amount_as_sent(client, seeded_db):
    """kind="goal"은 monthly_targets 합계로 required_amount를 덮어쓰지 않는다 — 월별 계획은
    필요금액을 나눈 페이스 참고치일 뿐, 필요금액은 사용자가 직접 정한 값 그대로다."""
    resp = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "goal",
            "name": "여행자금",
            "required_amount": "300000",
            "monthly_saving_amount": "0",
            "target_date": "2026-10-31",
            "monthly_targets": [
                {"year_month": "2026-09", "target_amount": "150000"},
                {"year_month": "2026-10", "target_amount": "150000"},
            ],
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["required_amount"] == "300000.00"
    assert [mt["year_month"] for mt in body["monthly_targets"]] == ["2026-09", "2026-10"]
    assert all(mt["is_auto_computed"] is False for mt in body["monthly_targets"])


def test_update_monthly_target_achieved(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "goal",
            "name": "명절비용",
            "required_amount": "100000",
            "monthly_saving_amount": "0",
            "target_date": "2026-09-30",
            "monthly_targets": [{"year_month": "2026-09", "target_amount": "100000"}],
        },
    ).json()

    resp = client.patch(
        f"/api/v1/financial-goals/{created['id']}/monthly-targets/2026-09",
        json={"achieved_amount": "100000"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["current_amount"] == "100000.00"
    assert body["progress_pct"] == "100"
    assert body["monthly_targets"][0]["is_achieved"] is True


def test_update_monthly_target_achieved_month_not_found(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "goal",
            "name": "명절비용",
            "required_amount": "100000",
            "monthly_saving_amount": "0",
            "target_date": "2026-09-30",
            "monthly_targets": [{"year_month": "2026-09", "target_amount": "100000"}],
        },
    ).json()

    resp = client.patch(
        f"/api/v1/financial-goals/{created['id']}/monthly-targets/2026-12",
        json={"achieved_amount": "1000"},
    )

    assert resp.status_code == 404


def test_update_monthly_target_achieved_goal_not_found(client, seeded_db):
    resp = client.patch(
        "/api/v1/financial-goals/999/monthly-targets/2026-09",
        json={"achieved_amount": "1000"},
    )
    assert resp.status_code == 404


def test_link_savings_product_already_linked_to_another_goal_returns_409(client, seeded_db):
    product = client.post(
        "/api/v1/savings-products",
        json={"name": "적금", "current_balance": "0", "monthly_saving_amount": "0", "product_type": "savings"},
    ).json()
    client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "여행자금",
            "required_amount": "5000000",
            "monthly_saving_amount": "200000",
            "funding_sources": [{"type": "savings_product", "id": product["id"]}],
        },
    )

    resp = client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "내집마련",
            "required_amount": "100000000",
            "monthly_saving_amount": "500000",
            "funding_sources": [{"type": "savings_product", "id": product["id"]}],
        },
    )

    assert resp.status_code == 409


def test_linking_real_estate_product_returns_400(client, seeded_db):
    product = client.post(
        "/api/v1/savings-products",
        json={"name": "우리집", "current_balance": "800000000", "monthly_saving_amount": "0", "product_type": "real_estate"},
    ).json()

    resp = client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "내집마련",
            "required_amount": "100000000",
            "monthly_saving_amount": "0",
            "funding_sources": [{"type": "savings_product", "id": product["id"]}],
        },
    )

    assert resp.status_code == 400
    assert resp.json()["detail"] == "부동산과 그 담보대출은 목표 자금으로 연동할 수 없어요."


def test_net_worth_goal_exclude_real_estate_round_trips(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={"kind": "net_worth", "priority": 1, "name": "순자산", "required_amount": "100000000", "monthly_saving_amount": "0", "exclude_real_estate": True},
    )
    assert created.status_code == 201
    assert created.json()["exclude_real_estate"] is True

    updated = client.put(
        f"/api/v1/financial-goals/{created.json()['id']}",
        json={"priority": 1, "name": "순자산", "target_age": None, "required_amount": "100000000", "monthly_saving_amount": "0", "exclude_real_estate": False},
    )
    assert updated.status_code == 200
    assert updated.json()["exclude_real_estate"] is False


def test_linking_savings_product_keeps_its_monthly_plan_amount(client, seeded_db):
    product = client.post(
        "/api/v1/savings-products",
        json={"name": "적금", "current_balance": "0", "monthly_saving_amount": "50000", "product_type": "savings"},
    ).json()

    client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "여행자금",
            "required_amount": "5000000",
            "monthly_saving_amount": "200000",
            "funding_sources": [{"type": "savings_product", "id": product["id"]}],
        },
    )

    updated_product = client.get("/api/v1/savings-products").json()[0]
    # 상품 월 계획(계획 탭)이 원본 — 목표 저장이 상품 값을 덮어쓰지 않고, 목표의 계획 월액이 상품 값을 따른다.
    assert updated_product["monthly_saving_amount"] == "50000.00"
    assert updated_product["linked_goal_id"] is not None
    [goal] = client.get("/api/v1/financial-goals").json()
    assert goal["planned_monthly_amount"] == "50000.00"


def test_delete_goal(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={"priority": 1, "name": "여행자금", "required_amount": "5000000", "monthly_saving_amount": "200000"},
    ).json()

    resp = client.delete(f"/api/v1/financial-goals/{created['id']}")

    assert resp.status_code == 204
    assert client.get("/api/v1/financial-goals").json() == []


def test_delete_goal_404_when_missing(client):
    assert client.delete("/api/v1/financial-goals/99999").status_code == 404


def test_cheer_goal_records_notification_with_sender_reaction(client, seeded_db):
    goal_id = client.post(
        "/api/v1/financial-goals",
        json={"priority": 1, "name": "여행", "required_amount": "1000000", "monthly_saving_amount": "100000"},
    ).json()["id"]

    resp = client.post(f"/api/v1/financial-goals/{goal_id}/cheer", json={"emoji": "💪", "message": "조금만 더!"})

    assert resp.status_code == 201
    notifications = client.get("/api/v1/notifications").json()
    [cheer] = [n for n in notifications["items"] if n["notif_type"] == "goal_cheer"]
    assert cheer["related_id"] == goal_id
    assert cheer["is_read"] is True  # 보낸 사람에게는 읽음 처리
    assert cheer["reactions"][0]["emoji"] == "💪"
    assert "조금만 더!" in cheer["detail"]


def test_cheer_goal_404_and_invalid_emoji(client, seeded_db):
    assert client.post("/api/v1/financial-goals/999/cheer", json={"emoji": "💪"}).status_code == 404
    goal_id = client.post(
        "/api/v1/financial-goals",
        json={"priority": 1, "name": "여행", "required_amount": "1000000", "monthly_saving_amount": "100000"},
    ).json()["id"]
    assert client.post(f"/api/v1/financial-goals/{goal_id}/cheer", json={"emoji": "🙂"}).status_code == 422


def test_growlio_insight_combines_performance_and_feasibility(client, seeded_db):
    from decimal import Decimal
    from unittest.mock import patch

    goal_id = client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "내집마련",
            "required_amount": "30000000",
            "monthly_saving_amount": "500000",
            "target_date": "2029-12-31",
            "current_amount": "10000000",
        },
    ).json()["id"]
    feasibility = {"required_return_pct": 4.2, "pv": 10000000.0, "n_months": 39, "note": None, "deposit_guide": []}
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 7.5}),
        patch("app.services.goal_service.growlio_client.fetch_goal_feasibility", return_value=feasibility) as mock_f,
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 200
    body = resp.json()
    assert body["performance"]["xirr_pct"] == 7.5
    assert body["feasibility"]["required_return_pct"] == 4.2
    # 현재 금액·목표·월 계획을 growlio에 넘긴다
    args = mock_f.call_args.args
    assert args[1] == Decimal("30000000")
    assert args[2] == Decimal("10000000")
    assert args[4] == Decimal("500000")


@pytest.mark.parametrize(
    ("performance", "feasibility"),
    [
        ({"xirr_pct": "높음"}, None),
        ({"xirr_pct": 7.5}, {"required_return_pct": 4.2, "n_months": 39}),  # pv 누락
    ],
)
def test_growlio_insight_malformed_response_is_502(client, seeded_db, performance, feasibility):
    from unittest.mock import patch

    goal_id = client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "내집마련",
            "required_amount": "30000000",
            "monthly_saving_amount": "500000",
            "target_date": "2029-12-31",
            "current_amount": "10000000",
        },
    ).json()["id"]
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value=performance),
        patch("app.services.goal_service.growlio_client.fetch_goal_feasibility", return_value=feasibility or {}),
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 502


def test_growlio_insight_404(client, seeded_db):
    assert client.get("/api/v1/financial-goals/999/growlio-insight").status_code == 404


def test_goal_list_looks_up_product_plans_once_not_per_goal(client, seeded_db, monkeypatch):
    from app.services import goal_progress_service

    for i in range(3):
        assert client.post(
            "/api/v1/financial-goals",
            json={"name": f"목표{i}", "required_amount": "1000000", "monthly_saving_amount": "10000"},
        ).status_code in (200, 201)
    calls = []
    real = goal_progress_service.savings_product_plan_service.planned_by_product_for_month
    monkeypatch.setattr(
        goal_progress_service.savings_product_plan_service,
        "planned_by_product_for_month",
        lambda db, ym: calls.append(ym) or real(db, ym),
    )

    goals = client.get("/api/v1/financial-goals").json()

    assert len(goals) == 3
    assert len(calls) == 1


def _goal_linked_to_growlio(client, seeded_db, growlio_ids=("g-1", "g-2")):
    from decimal import Decimal

    from app.models.savings_product import SavingsProduct

    db = seeded_db["db"]
    products = [
        SavingsProduct(
            name=f"ETF {gid}",
            current_balance=Decimal("5000000"),
            monthly_saving_amount=Decimal("500000"),
            product_type="investment",
            growlio_account_id=gid,
        )
        for gid in growlio_ids
    ]
    db.add_all(products)
    db.commit()
    return client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "노후자금",
            "required_amount": "100000000",
            "monthly_saving_amount": "0",
            "funding_sources": [{"type": "savings_product", "id": p.id} for p in products],
        },
    ).json()["id"]


def test_growlio_insight_adds_linked_account_return_eta_and_direct_deposits(client, seeded_db, frozen_today):
    from unittest.mock import patch

    from app.utils.dates import shift_month, year_month_str

    goal_id = _goal_linked_to_growlio(client, seeded_db)
    perf = {"xirr_pct": 8.0, "current_value_krw": 10000000.0, "net_invested_krw": 9000000.0, "account_count": 2}
    deposits = [
        {"account_id": "g-1", "month": "2026-09", "net_deposit_krw": 300000.0},
        {"account_id": "g-2", "month": "2026-09", "net_deposit_krw": 200000.0},
        {"account_id": "g-1", "month": "2026-10", "net_deposit_krw": 0.0},
    ]
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 5.0}),
        patch("app.services.goal_service.growlio_client.fetch_account_performance", return_value=perf) as mock_perf,
        patch("app.services.goal_service.growlio_client.fetch_net_deposits", return_value=deposits) as mock_dep,
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 200
    body = resp.json()
    assert body["linked_performance"]["xirr_pct"] == 8.0
    assert body["eta_with_actual_return_year_month"] is not None
    # 같은 달은 계좌 합, 0원인 달은 뺀다
    assert body["direct_deposits"] == [{"month": "2026-09", "amount": "500000.0"}]
    mock_perf.assert_called_once()
    assert sorted(mock_perf.call_args.args[1]) == ["g-1", "g-2"]
    assert mock_dep.call_args.args[2] == year_month_str(shift_month(frozen_today, -5))


def test_growlio_insight_survives_unavailable_linked_endpoints(client, seeded_db):
    from unittest.mock import patch

    from app.services.growlio_client import GrowlioRequestError

    goal_id = _goal_linked_to_growlio(client, seeded_db, growlio_ids=("g-1",))
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 5.0}),
        patch(
            "app.services.goal_service.growlio_client.fetch_account_performance",
            side_effect=GrowlioRequestError("404"),
        ),
        patch("app.services.goal_service.growlio_client.fetch_net_deposits", side_effect=GrowlioRequestError("404")),
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 200
    body = resp.json()
    assert body["performance"]["xirr_pct"] == 5.0
    assert body["linked_performance"] is None
    assert body["eta_with_actual_return_year_month"] is None
    assert body["direct_deposits"] == []


@pytest.mark.parametrize(
    ("perf", "deposits"),
    [
        ({"xirr_pct": "not-a-number"}, [{"month": "2026-09"}]),  # 숫자 아닌 수익률, 금액 키 누락
        ({"xirr_pct": 5.0}, [{"month": "2026-09", "net_deposit_krw": None}]),  # 필수 칸 누락, None 금액
    ],
)
def test_growlio_insight_survives_malformed_linked_responses(client, seeded_db, perf, deposits):
    """응답 형태가 예상과 달라도 목표 상세 전체가 500이 되지 않고 그 필드만 비운다."""
    from unittest.mock import patch

    goal_id = _goal_linked_to_growlio(client, seeded_db, growlio_ids=("g-1",))
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 5.0}),
        patch("app.services.goal_service.growlio_client.fetch_account_performance", return_value=perf),
        patch("app.services.goal_service.growlio_client.fetch_net_deposits", return_value=deposits),
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 200
    body = resp.json()
    assert body["linked_performance"] is None
    assert body["eta_with_actual_return_year_month"] is None
    assert body["direct_deposits"] == []


def test_growlio_insight_without_compound_eta_when_return_is_minus_100_or_less(client, seeded_db):
    from unittest.mock import patch

    goal_id = _goal_linked_to_growlio(client, seeded_db, growlio_ids=("g-1",))
    perf = {"xirr_pct": -150.0, "current_value_krw": 1000.0, "net_invested_krw": 5000.0, "account_count": 1}
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 5.0}),
        patch("app.services.goal_service.growlio_client.fetch_account_performance", return_value=perf),
        patch("app.services.goal_service.growlio_client.fetch_net_deposits", return_value=[]),
    ):
        body = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight").json()

    assert body["linked_performance"]["xirr_pct"] == -150.0
    assert body["eta_with_actual_return_year_month"] is None


def test_growlio_insight_skips_linked_calls_without_growlio_links(client, seeded_db):
    from unittest.mock import patch

    goal_id = client.post(
        "/api/v1/financial-goals",
        json={"priority": 1, "name": "여행", "required_amount": "1000000", "monthly_saving_amount": "100000"},
    ).json()["id"]
    with (
        patch("app.services.goal_service.growlio_client.fetch_performance", return_value={"xirr_pct": 5.0}),
        patch("app.services.goal_service.growlio_client.fetch_account_performance") as mock_perf,
        patch("app.services.goal_service.growlio_client.fetch_net_deposits") as mock_dep,
    ):
        resp = client.get(f"/api/v1/financial-goals/{goal_id}/growlio-insight")

    assert resp.status_code == 200
    mock_perf.assert_not_called()
    mock_dep.assert_not_called()


def test_second_net_worth_goal_returns_409(client, seeded_db):
    body = {"kind": "net_worth", "priority": 1, "name": "순자산", "required_amount": "500000000", "monthly_saving_amount": "0"}
    first = client.post("/api/v1/financial-goals", json=body)
    assert first.status_code == 201
    assert first.json()["kind"] == "net_worth"

    resp = client.post("/api/v1/financial-goals", json=body)

    assert resp.status_code == 409


def test_create_goal_with_missing_funding_source_is_400(client):
    resp = client.post(
        "/api/v1/financial-goals",
        json={
            "priority": 1,
            "name": "여행자금",
            "required_amount": "5000000",
            "monthly_saving_amount": "200000",
            "funding_sources": [{"type": "account", "id": 999999}],
        },
    )
    assert resp.status_code == 400
_SNAPSHOT_FETCH = "app.services.growlio_goal_snapshot_service.growlio_client.fetch_investment_goal"
_SNAPSHOT_PAYLOAD = {
    "is_configured": True,
    "goal_amount": 300_000_000.0,
    "goal_annual_return_pct": 6.0,
    "annual_deposit_goal": 12_000_000.0,
    "annual_dividend_goal": None,
    "monthly_deposit_amount": 1_000_000.0,
    "retirement_target_year": 2045,
    "investable_assets_krw": 120_000_000.4,
    "annual_deposit_current": 9_000_000.0,
    "estimated_annual_dividend": 1_500_000.0,
    "actual_return_pct": 7.256,
}


def test_refresh_growlio_snapshot_returns_saved_values(client, seeded_db):
    from unittest.mock import patch

    with patch(_SNAPSHOT_FETCH, return_value=_SNAPSHOT_PAYLOAD) as fetch:
        resp = client.post("/api/v1/financial-goals/growlio-snapshot/refresh")
    assert resp.status_code == 200
    fetch.assert_called_once_with("test-bearer-token")
    body = resp.json()
    assert body["user_id"] == str(seeded_db["user"].id)
    assert body["is_configured"] is True
    assert Decimal(body["goal_amount"]) == Decimal("300000000")
    assert Decimal(body["monthly_deposit_amount"]) == Decimal("1000000")


def test_refresh_growlio_snapshot_maps_growlio_errors(client):
    from unittest.mock import patch

    from app.services import growlio_client

    with patch(_SNAPSHOT_FETCH, side_effect=growlio_client.GrowlioNotConfiguredError("off")):
        assert client.post("/api/v1/financial-goals/growlio-snapshot/refresh").status_code == 501
    with patch(_SNAPSHOT_FETCH, side_effect=growlio_client.GrowlioRequestError("down", upstream_status=503)):
        assert client.post("/api/v1/financial-goals/growlio-snapshot/refresh").status_code == 502


def test_archive_and_unarchive_goal_http(client, seeded_db):
    from app.services import goal_service

    db = seeded_db["db"]
    goal = goal_service.create_goal(db, priority=1, name="여행", target_age=None, required_amount=Decimal("100"), monthly_saving_amount=Decimal("0"))

    resp = client.post(f"/api/v1/financial-goals/{goal.id}/archive", json={"release_funding": True})
    assert resp.status_code == 200
    assert resp.json()["archived_at"] is not None
    assert "achieved_on" in resp.json()

    assert client.post(f"/api/v1/financial-goals/{goal.id}/unarchive").json()["archived_at"] is None
    assert client.post("/api/v1/financial-goals/999999/archive", json={}).status_code == 404

    net_worth = goal_service.create_goal(db, priority=1, name="순자산", target_age=None, required_amount=Decimal("1"), monthly_saving_amount=Decimal("0"), kind="net_worth")
    assert client.post(f"/api/v1/financial-goals/{net_worth.id}/archive", json={}).status_code == 409


def test_archived_goal_edit_returns_409(client, seeded_db):
    created = client.post(
        "/api/v1/financial-goals",
        json={
            "kind": "goal",
            "name": "명절비용",
            "required_amount": "100000",
            "monthly_saving_amount": "0",
            "target_date": "2026-09-30",
            "monthly_targets": [{"year_month": "2026-09", "target_amount": "100000"}],
        },
    ).json()
    assert client.post(f"/api/v1/financial-goals/{created['id']}/archive", json={}).status_code == 200

    resp = client.patch(
        f"/api/v1/financial-goals/{created['id']}/monthly-targets/2026-09", json={"achieved_amount": "1"}
    )
    assert resp.status_code == 409
    assert "보관" in resp.json()["detail"]
    put = client.put(
        f"/api/v1/financial-goals/{created['id']}",
        json={"name": "바꿈", "required_amount": "1", "monthly_saving_amount": "0", "priority": 1, "target_age": None},
    )
    assert put.status_code == 409


def test_cap_suggestion_takes_repeated_category_ids(client, seeded_db, frozen_today):
    # frozen_today = 2026-07-15 — 센 달은 4·5·6월, 6월(30일)만 기록이 있다
    from tests.factories import make_transaction

    db, user = seeded_db["db"], seeded_db["user"]
    make_transaction(db, user, seeded_db["food"], "20000", frozen_today.replace(month=6, day=3))
    make_transaction(db, user, seeded_db["events"], "10000", frozen_today.replace(month=6, day=4))
    food, events = seeded_db["food"].id, seeded_db["events"].id

    resp = client.get(
        f"/api/v1/financial-goals/cap-suggestion?category_ids={food}&category_ids={events}"
        "&start_date=2026-08-01&end_date=2026-08-10"
    )

    assert resp.status_code == 200
    assert resp.json() == {
        "months_counted": 1,
        "period_days": 10,
        "average_amount": "10000",  # 하루 1000원 × 10일
        "options": [
            {"off_pct": 0, "amount": "10000"},
            {"off_pct": 10, "amount": "9000"},
            {"off_pct": 20, "amount": "8000"},
        ],
    }


def test_cap_suggestion_rejects_bad_input(client, seeded_db, frozen_today):
    base = "/api/v1/financial-goals/cap-suggestion?start_date=2026-08-01&end_date=2026-08-31"

    assert client.get(base).status_code == 422  # 카테고리 없음
    assert client.get(f"{base}&category_ids={2**31}").status_code == 422
    too_many = "".join(f"&category_ids={i}" for i in range(1, 22))
    assert client.get(base + too_many).status_code == 422
    income = client.get(f"{base}&category_ids={seeded_db['salary'].id}")
    assert income.status_code == 400
    assert income.json()["detail"] == "'급여'은(는) 지출 카테고리가 아니라 상한을 정할 수 없어요."
    reversed_period = client.get(
        f"/api/v1/financial-goals/cap-suggestion?category_ids={seeded_db['food'].id}"
        "&start_date=2026-08-31&end_date=2026-08-01"
    )
    assert reversed_period.status_code == 400
