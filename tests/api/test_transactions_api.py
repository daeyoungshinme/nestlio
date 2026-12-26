import uuid
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.category import Category
from app.models.transaction import Transaction
from app.services import transaction_service
from tests.factories import make_transaction, make_user


def test_create_transaction(client, seeded_db):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/transactions",
        json={
            "amount": "12000",
            "type": "expense",
            "category_id": food.id,
            "transaction_date": "2026-07-05",
            "description": "점심",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["category"]["name"] == "식비"
    assert resp.json()["description"] == "점심"


def test_create_transaction_sets_warning_header_when_growlio_push_fails(client, seeded_db):
    from app.models.category import Category
    from app.models.savings_product import SavingsProduct
    from app.services import growlio_client

    db = seeded_db["db"]
    savings_category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(
        name="적금", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"),
        growlio_account_id="growlio-acct-1",
    )
    db.add_all([savings_category, product])
    db.commit()
    db.refresh(savings_category)
    db.refresh(product)

    with patch.object(growlio_client, "push_transaction", side_effect=growlio_client.GrowlioRequestError("boom")):
        resp = client.post(
            "/api/v1/transactions",
            json={
                "amount": "50000",
                "type": "expense",
                "category_id": savings_category.id,
                "transaction_date": "2026-07-05",
                "savings_product_id": product.id,
            },
        )

    assert resp.status_code == 201
    assert resp.headers.get("x-growlio-sync-warning") == "1"


def test_create_transaction_without_growlio_link_has_no_warning_header(client, seeded_db):
    food = seeded_db["food"]
    resp = client.post(
        "/api/v1/transactions",
        json={
            "amount": "12000",
            "type": "expense",
            "category_id": food.id,
            "transaction_date": "2026-07-05",
        },
    )
    assert resp.status_code == 201
    assert "x-growlio-sync-warning" not in resp.headers


def test_update_transaction(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    tx = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1))

    resp = client.put(
        f"/api/v1/transactions/{tx.id}",
        json={
            "amount": "20000",
            "type": "expense",
            "category_id": rent.id,
            "transaction_date": "2026-07-02",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["category"]["name"] == "주거비"
    assert Decimal(resp.json()["amount"]) == Decimal("20000")


def test_update_transaction_checks_budget_threshold_for_edited_category_and_month(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    tx = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1))

    with patch("app.services.notification_service.check_and_alert_budget_threshold") as alert:
        resp = client.put(
            f"/api/v1/transactions/{tx.id}",
            json={"amount": "900000", "type": "expense", "category_id": rent.id, "transaction_date": "2026-06-30"},
        )

    assert resp.status_code == 200
    alert.assert_called_once()
    assert alert.call_args.args == (db, rent.id, "2026-06")


def test_update_transaction_to_income_skips_budget_threshold(client, seeded_db):
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    tx = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 1))

    with patch("app.services.notification_service.check_and_alert_budget_threshold") as alert:
        resp = client.put(
            f"/api/v1/transactions/{tx.id}",
            json={"amount": "10000", "type": "income", "category_id": salary.id, "transaction_date": "2026-07-01"},
        )

    assert resp.status_code == 200
    alert.assert_not_called()


def test_update_unknown_transaction_returns_404(client):
    resp = client.put(
        "/api/v1/transactions/999999",
        json={"amount": "1000", "type": "expense", "category_id": 1, "transaction_date": "2026-07-01"},
    )
    assert resp.status_code == 404


def test_delete_transaction(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"), transaction_date=date(2026, 7, 1))

    resp = client.delete(f"/api/v1/transactions/{tx.id}")
    assert resp.status_code == 204
    assert db.get(Transaction, tx.id) is None


def test_list_transactions_filters_by_date_range(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 7, 15))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("2000"), transaction_date=date(2026, 8, 1))

    resp = client.get("/api/v1/transactions", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert Decimal(body["totals"]["expense"]) == Decimal("1000")


def test_bulk_delete_transactions(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx1 = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 7, 1))
    tx2 = transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("2000"), transaction_date=date(2026, 7, 2))

    resp = client.post("/api/v1/transactions/bulk-delete", json={"ids": [tx1.id, tx2.id, 999999]})

    assert resp.status_code == 200
    body = resp.json()
    assert body["deleted"] == 2
    assert body["failed"] == [999999]
    assert body["refunds_deleted"] == 0
    assert db.get(Transaction, tx1.id) is None
    assert db.get(Transaction, tx2.id) is None


def test_list_transactions_filters_by_search_query(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 5), description="스타벅스 커피"
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1), description="월세"
    )

    resp = client.get(
        "/api/v1/transactions",
        params={"date_from": "2026-07-01", "date_to": "2026-07-31", "q": "커피"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["description"] == "스타벅스 커피"


def test_list_transactions_search_query_matches_category_name(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 5))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1))

    resp = client.get(
        "/api/v1/transactions",
        params={"date_from": "2026-07-01", "date_to": "2026-07-31", "q": "식비"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["category"]["name"] == "식비"


def test_import_csv(client):
    csv_text = "날짜,구분,카테고리,금액,메모\n2026-07-05,지출,식비,10000,점심\n"
    resp = client.post(
        "/api/v1/transactions/import",
        files={"file": ("import.csv", csv_text.encode("utf-8-sig"), "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json()["created"] == 1
    assert resp.json()["skipped"] == []
    assert resp.json()["auto_categorized"] == []
    assert resp.json()["unmatched_accounts"] == []
    assert resp.json()["updated"] == 0


def test_import_csv_fills_blank_category_from_memo_history(client):
    csv_text = "날짜,구분,카테고리,금액,메모\n2026-07-05,지출,식비,10000,점심\n2026-07-06,지출,,8000,점심\n"
    resp = client.post(
        "/api/v1/transactions/import",
        files={"file": ("import.csv", csv_text.encode("utf-8-sig"), "text/csv")},
    )
    assert resp.status_code == 200
    assert resp.json()["created"] == 2
    assert resp.json()["auto_categorized"] == [{"line": 2, "description": "점심", "category_name": "식비", "source": "history"}]


def test_import_csv_with_fallback_category(client, seeded_db):
    resp = client.post(
        "/api/v1/transactions/import",
        files={"file": ("import.csv", "2026-07-05,지출,,5000,처음보는가게\n".encode("utf-8-sig"), "text/csv")},
        data={"fallback_category_id": str(seeded_db["events"].id)},
    )
    assert resp.status_code == 200
    assert resp.json()["auto_categorized"][0]["source"] == "fallback"


def test_import_csv_with_project_item(client):
    project = client.post("/api/v1/expense-projects", json={"name": "결혼", "items": [{"name": "예식장"}]}).json()
    item_id = project["items"][0]["id"]
    files = {"file": ("import.csv", "2026-07-05,지출,식비,5000,계약금\n".encode(), "text/csv")}
    resp = client.post("/api/v1/transactions/import", files=files, data={"project_item_id": str(item_id)})
    assert resp.status_code == 200
    assert resp.json()["unmatched_project_items"] == []
    detail = client.get(f"/api/v1/expense-projects/{project['id']}").json()
    assert detail["items"][0]["transaction_count"] == 1
    assert client.post("/api/v1/transactions/import", files=files, data={"project_item_id": "999"}).status_code == 400


def test_import_csv_undecodable_file_returns_400(client):
    # UTF-8도 CP949도 아닌 바이트(0xFF 0xFF는 CP949 선행바이트로도 무효) → 500이 아니라 안내 400
    resp = client.post(
        "/api/v1/transactions/import",
        files={"file": ("import.csv", b"\xff\xff\xff", "text/csv")},
    )
    assert resp.status_code == 400
    assert "인코딩" in resp.json()["detail"]


def test_import_csv_over_size_limit_returns_413(client, monkeypatch):
    monkeypatch.setattr("app.services.transaction_import_service.settings.max_upload_size_mb", 1)
    oversized = b"a" * (1024 * 1024 + 1)

    resp = client.post("/api/v1/transactions/import", files={"file": ("big.csv", oversized, "text/csv")})

    assert resp.status_code == 413


def test_category_breakdown(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 5))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"), transaction_date=date(2026, 7, 6))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("30000"), transaction_date=date(2026, 7, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("9999"), transaction_date=date(2026, 8, 1))

    resp = client.get(
        "/api/v1/transactions/category-breakdown",
        params={"date_from": "2026-07-01", "date_to": "2026-07-31"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert body[0]["category_id"] == rent.id
    assert Decimal(body[0]["amount"]) == Decimal("30000")
    assert body[1]["category_id"] == food.id
    assert Decimal(body[1]["amount"]) == Decimal("15000")


def test_category_breakdown_owner_filter_uses_who_spent_not_who_recorded(client, seeded_db):
    """가계부 사람 필터는 실제로 쓴 사람(owner_user_id) 기준 — 배우자 몫을 내가 대신 입력해도 배우자 쪽에 잡힌다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db, id=uuid.uuid4(), email="spouse@example.com", display_name="배우자")
    common = {"user_id": user.id, "category_id": food.id, "type_": "expense", "transaction_date": date(2026, 7, 5)}
    transaction_service.create_transaction(db, amount=Decimal("1000"), owner_user_id=user.id, **common)
    transaction_service.create_transaction(db, amount=Decimal("2000"), owner_user_id=spouse.id, **common)
    transaction_service.create_transaction(db, amount=Decimal("4000"), owner_user_id=None, **common)
    params = {"date_from": "2026-07-01", "date_to": "2026-07-31"}

    def total(owner: str) -> Decimal:
        resp = client.get("/api/v1/transactions/category-breakdown", params={**params, "owner": owner})
        assert resp.status_code == 200
        return sum((Decimal(r["amount"]) for r in resp.json()), Decimal("0"))

    assert total(str(user.id)) == Decimal("1000")
    assert total(str(spouse.id)) == Decimal("2000")
    assert total("shared") == Decimal("4000")
    assert client.get("/api/v1/transactions/category-breakdown", params={**params, "owner": "nobody"}).status_code == 422


def test_category_breakdown_defaults_to_expense_type(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"), transaction_date=date(2026, 7, 5))

    resp = client.get(
        "/api/v1/transactions/category-breakdown",
        params={"date_from": "2026-07-01", "date_to": "2026-07-31", "type": "income"},
    )

    assert resp.status_code == 200
    assert resp.json() == []


def test_export_csv(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("3000"), transaction_date=date(2026, 7, 5), description="커피")

    resp = client.get("/api/v1/transactions/export.csv", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert "커피" in resp.content.decode("utf-8-sig")


def test_unknown_api_path_is_404(client):
    # 삭제된 GET /transactions/{id}를 부르는 구버전 화면은 명확한 오류를 받아야 한다.
    assert client.get("/api/v1/transactions/123").status_code in (404, 405)


def test_list_transactions_totals_follow_search_query(client, seeded_db):
    """합계는 목록과 같은 집합이어야 한다 — 검색 중에도 기간 전체 합계가 나오던 회귀."""
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("10000"), transaction_date=date(2026, 7, 5), description="스타벅스 커피"
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 7, 1), description="월세"
    )

    resp = client.get(
        "/api/v1/transactions",
        params={"date_from": "2026-07-01", "date_to": "2026-07-31", "q": "커피"},
    )

    assert Decimal(resp.json()["totals"]["expense"]) == Decimal("10000")


def test_list_transactions_search_without_dates_includes_future_rows_in_totals(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("7000"), transaction_date=date(2099, 1, 1), description="미래 커피"
    )

    body = client.get("/api/v1/transactions", params={"q": "커피"}).json()

    assert len(body["items"]) == 1
    assert Decimal(body["totals"]["expense"]) == Decimal("7000")


def test_creating_savings_transaction_leaves_partner_saving_notification(client, seeded_db):
    from app.models.category import Category
    from app.models.savings_product import SavingsProduct

    db = seeded_db["db"]
    savings_category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(name="적금", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add_all([savings_category, product])
    db.commit()

    resp = client.post(
        "/api/v1/transactions",
        json={
            "amount": "50000",
            "type": "expense",
            "category_id": savings_category.id,
            "transaction_date": "2026-07-05",
            "savings_product_id": product.id,
        },
    )

    assert resp.status_code == 201
    items = client.get("/api/v1/notifications").json()["items"]
    partner = [n for n in items if n["notif_type"] == "partner_saving"]
    assert len(partner) == 1
    assert partner[0]["detail"] == 'Spouse 1님이 "적금"에 50,000원 저축했어요'
    # 기록한 본인에게는 읽음 처리돼 안 읽은 알림으로 잡히지 않는다
    assert partner[0]["is_read"] is True


def test_big_expense_leaves_notification_for_partner(client, seeded_db, frozen_today):
    from tests.factories import make_user

    make_user(seeded_db["db"])
    resp = client.post(
        "/api/v1/transactions",
        json={
            "amount": "600000",
            "type": "expense",
            "category_id": seeded_db["food"].id,
            "transaction_date": frozen_today.isoformat(),
            "description": "가전",
        },
    )

    assert resp.status_code == 201
    items = client.get("/api/v1/notifications").json()["items"]
    big = [n for n in items if n["notif_type"] == "big_expense"]
    assert len(big) == 1
    assert big[0]["related_id"] == resp.json()["id"]
    assert big[0]["detail"] == "Spouse 1님이 큰 지출을 적었어요: 7/15 가전 600,000원"


def test_get_single_transaction(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12000"),
        transaction_date=date(2026, 7, 1), description="점심",
    )

    body = client.get(f"/api/v1/transactions/{tx.id}").json()

    assert (body["id"], body["description"], Decimal(body["amount"])) == (tx.id, "점심", Decimal("12000"))
    assert client.get("/api/v1/transactions/999999").status_code == 404
    # 같은 접두어의 고정 경로는 그대로 그 엔드포인트로 간다
    assert client.get("/api/v1/transactions/estimated").status_code == 200
    assert client.get("/api/v1/transactions/questions").status_code == 200


def test_category_suggestion_history_then_keyword_then_null(client, seeded_db, frozen_today):
    """폼의 메모 → 카테고리 제안: 과거 이력이 키워드보다 먼저, 둘 다 없으면 null. 이력은 최근 1년만."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2025, 7, 1), description="쿠팡이츠 주문",  # 1년 넘은 이력 — 키워드 제안으로 내려간다
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 7, 1), description="스타벅스 역삼점",
    )

    def suggest(memo: str, type_: str = "expense"):
        resp = client.get("/api/v1/transactions/category-suggestion", params={"type": type_, "memo": memo})
        assert resp.status_code == 200
        return resp.json()

    assert suggest("스타벅스 역삼점") == {"category_id": rent.id, "category_name": "주거비", "source": "history"}
    keyword = suggest("쿠팡이츠 주문")
    assert keyword["category_name"] == "식비" and keyword["source"] == "keyword"
    assert suggest("처음보는가게") is None
    assert suggest("쿠팡이츠 주문", "income") is None  # 키워드 사전은 지출만
    assert suggest("  ") is None
    assert suggest("스") is None  # 한 글자는 거의 모든 학습 메모에 걸린다


def test_category_suggestion_skips_savings_category(client, seeded_db, frozen_today):
    db, user = seeded_db["db"], seeded_db["user"]
    savings = Category(name="저축/투자", type="fixed", color="#10b981", sort_order=0, is_savings=True)
    db.add(savings)
    db.commit()
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=savings.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 7, 1), description="적금 이체",
    )

    resp = client.get("/api/v1/transactions/category-suggestion", params={"type": "expense", "memo": "적금 이체"})

    assert resp.json() is None


def test_deleted_transactions_list_and_restore(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("3000"), transaction_date=date(2026, 7, 5), description="커피"
    )
    assert client.delete(f"/api/v1/transactions/{tx.id}").status_code == 204
    # 모델 default(now_kst)는 frozen_today로 고정되지 않는다 — 고정된 "지금" 기준 보관 기간 안으로 맞춘다
    # (실제 시계가 고정 날짜보다 31일 넘게 뒤면 목록에서 빠져 테스트가 날짜에 따라 갈린다).
    from datetime import datetime

    from app.models.deleted_transaction import DeletedTransaction

    db.get(DeletedTransaction, tx.id).deleted_at = datetime.combine(frozen_today, datetime.min.time())
    db.commit()

    listed = client.get("/api/v1/transactions/deleted")
    assert listed.status_code == 200
    [row] = listed.json()
    assert (row["id"], row["description"], row["category_name"], row["amount"]) == (tx.id, "커피", "식비", "3000.00")
    assert row["deleted_by_name"] == user.display_name

    restored = client.post(f"/api/v1/transactions/deleted/{tx.id}/restore")
    assert restored.status_code == 200
    body = restored.json()
    assert body["transaction"]["id"] == tx.id and body["transaction"]["description"] == "커피"
    assert body["warnings"] == []
    assert client.get("/api/v1/transactions/deleted").json() == []
    assert client.post(f"/api/v1/transactions/deleted/{tx.id}/restore").status_code == 404


def test_refund_endpoint(client, seeded_db):
    user, food = seeded_db["user"], seeded_db["food"]
    tx = make_transaction(seeded_db["db"], user, food, "30000")
    url = f"/api/v1/transactions/{tx.id}/refund"
    body = {"amount": "10000", "transaction_date": "2026-08-10"}

    created = client.post(url, json=body)
    assert created.status_code == 201
    assert Decimal(created.json()["amount"]) == Decimal("-10000")
    assert created.json()["refund_of_id"] == tx.id
    listed = client.get("/api/v1/transactions", params={"date_from": "2026-08-01", "date_to": "2026-08-31"}).json()
    assert {Decimal(i["refunded_amount"]) for i in listed["items"]} == {Decimal("0"), Decimal("10000")}

    assert client.post(url, json={**body, "amount": "20001"}).status_code == 409
    assert client.post(url, json={**body, "amount": "0"}).status_code == 400
    assert client.post(url, json={**body, "amount": "-1"}).status_code == 422
    assert client.post("/api/v1/transactions/99999/refund", json=body).status_code == 404


def test_moving_original_after_its_refund_is_400(client, seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    client.post(f"/api/v1/transactions/{tx.id}/refund", json={"amount": "1000", "transaction_date": "2026-08-10"})
    body = {"amount": "30000", "type": "expense", "category_id": food.id, "transaction_date": "2026-08-11"}

    resp = client.put(f"/api/v1/transactions/{tx.id}", json=body)

    assert resp.status_code == 400
    assert "2026-08-10" in resp.json()["detail"]


def test_list_transactions_new_filters_and_validation(client, seeded_db):
    from tests.factories import make_transaction

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", owner_user_id=user.id)
    make_transaction(db, user, food, "50000")
    params = {"date_from": "2026-08-01", "date_to": "2026-08-31"}

    resp = client.get("/api/v1/transactions", params=params | {"owner": "shared", "min_amount": "10000"})
    assert resp.status_code == 200
    body = resp.json()
    assert [item["amount"] for item in body["items"]] == ["50000.00"]
    assert body["truncated"] is False and float(body["totals"]["expense"]) == 50000

    rent_only = client.get("/api/v1/transactions", params=params | {"category_type": "fixed", "savings": "false"}).json()
    assert rent_only["items"] == []
    assert len(client.get("/api/v1/transactions", params=params | {"category_type": "variable"}).json()["items"]) == 2

    for bad in (
        {"owner": "someone"},
        {"source": "csv"},
        {"min_amount": "-1"},
        {"card_id": str(2**31)},
        {"category_type": "monthly"},
        {"savings": "maybe"},
    ):
        assert client.get("/api/v1/transactions", params=params | bad).status_code == 422, bad


def test_loan_link_round_trip_and_omitted_field_keeps_it(client, seeded_db):
    loan = client.post("/api/v1/loans", json={"name": "대출", "balance": "12000000", "interest_rate": "6"}).json()
    payload = {
        "amount": "1000000", "type": "expense", "category_id": seeded_db["rent"].id, "transaction_date": "2026-12-05",
    }
    created = client.post("/api/v1/transactions", json={**payload, "loan_id": loan["id"]})
    assert created.status_code == 201
    assert (created.json()["loan_id"], Decimal(created.json()["loan_principal"])) == (loan["id"], Decimal("940000"))

    url = f"/api/v1/transactions/{created.json()['id']}"
    assert client.put(url, json=payload).json()["loan_id"] == loan["id"]
    assert client.put(url, json={**payload, "loan_id": None}).json()["loan_id"] is None
    assert Decimal(client.get("/api/v1/loans").json()[0]["balance"]) == Decimal("12000000")
    assert client.post("/api/v1/transactions", json={**payload, "loan_id": 9999}).status_code == 400


def test_split_endpoint(client, seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    tx = make_transaction(db, user, food, "87000")
    url = f"/api/v1/transactions/{tx.id}/split"
    body = {"original_amount": "87000.00", "parts": [{"category_id": rent.id, "amount": "27000"}]}

    created = client.post(url, json=body)

    assert created.status_code == 201
    assert [Decimal(row["amount"]) for row in created.json()] == [Decimal("60000"), Decimal("27000")]
    assert client.post(url, json=body).status_code == 409  # 두 번 눌러도 또 나뉘지 않는다
    assert client.post(url, json={**body, "original_amount": "60000", "parts": []}).status_code == 422
    too_much = {"original_amount": "60000", "parts": [{"category_id": rent.id, "amount": "60000"}]}
    assert client.post(url, json=too_much).status_code == 400
    assert client.post("/api/v1/transactions/99999/split", json=body).status_code == 404


def test_confirm_estimated_amount(client, seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    tx = make_transaction(db, user, rent, "200000", description="관리비", amount_estimated=True)
    url = f"/api/v1/transactions/{tx.id}/confirm-amount"

    listed = client.get("/api/v1/transactions/estimated").json()
    assert [(row["id"], row["amount_estimated"]) for row in listed] == [(tx.id, True)]
    assert client.post(url, json={"amount": "-1"}).status_code == 422
    saved = client.post(url, json={"amount": "187400"})

    assert (saved.status_code, Decimal(saved.json()["amount"])) == (200, Decimal("187400"))
    assert client.get("/api/v1/transactions/estimated").json() == []
    assert client.post(url, json={"amount": "1"}).status_code == 409
    assert client.post("/api/v1/transactions/99999/confirm-amount", json={"amount": "1"}).status_code == 404


def test_foreign_amount_saved_kept_when_omitted_and_cleared_with_null(client, seeded_db):
    food = seeded_db["food"]
    base = {"amount": "13500", "type": "expense", "category_id": food.id, "transaction_date": "2026-08-10"}

    created = client.post("/api/v1/transactions", json={**base, "foreign_currency": "USD", "foreign_amount": "10.5"})
    assert created.status_code == 201
    tx_id = created.json()["id"]
    assert (created.json()["foreign_currency"], Decimal(created.json()["foreign_amount"])) == ("USD", Decimal("10.5"))

    # 칸을 모르는 옛 화면의 저장은 외화를 지우지 않는다
    kept = client.put(f"/api/v1/transactions/{tx_id}", json={**base, "amount": "14000"}).json()
    assert (kept["foreign_currency"], Decimal(kept["foreign_amount"])) == ("USD", Decimal("10.5"))

    cleared = client.put(
        f"/api/v1/transactions/{tx_id}", json={**base, "foreign_currency": None, "foreign_amount": None}
    ).json()
    assert (cleared["foreign_currency"], cleared["foreign_amount"]) == (None, None)


@pytest.mark.parametrize(
    "extra",
    [
        {"foreign_currency": "USD"},  # 금액 없이 통화만
        {"foreign_amount": "10"},  # 통화 없이 금액만
        {"foreign_currency": "KRW", "foreign_amount": "10"},  # 목록에 없는 통화
        {"foreign_currency": "USD", "foreign_amount": "0"},  # 0은 적을 이유가 없다
    ],
)
def test_foreign_amount_needs_pair_known_currency_and_positive_amount(client, seeded_db, extra):
    body = {"amount": "13500", "type": "expense", "category_id": seeded_db["food"].id, "transaction_date": "2026-08-10"}

    resp = client.post("/api/v1/transactions", json={**body, **extra})

    assert resp.status_code == 422
