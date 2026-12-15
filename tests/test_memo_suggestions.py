"""거래 입력 폼의 메모 자동완성."""

from datetime import date
from decimal import Decimal

from app.services import transaction_refund_service, transaction_service
from tests.factories import make_transaction

TODAY = date(2026, 8, 20)


def _memos(db, q, type_="expense"):
    return [(s["description"], s["count"]) for s in transaction_service.memo_suggestions(db, type_, q, TODAY)]


def test_prefix_matches_first_then_most_used(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", date(2026, 8, 1), description="강남 스타벅스")
    make_transaction(db, user, food, "5000", date(2026, 8, 2), description="강남 스타벅스")
    make_transaction(db, user, food, "5000", date(2026, 8, 3), description="스타벅스 역삼점")
    make_transaction(db, user, food, "5000", date(2026, 8, 4), description="스타벅스 강남점")
    make_transaction(db, user, food, "5000", date(2026, 8, 5), description=" 스타벅스 강남점 ")  # 같은 메모로 본다

    assert _memos(db, "스타") == [("스타벅스 강남점", 2), ("스타벅스 역삼점", 1), ("강남 스타벅스", 2)]


def test_uses_the_latest_category_and_skips_the_exact_memo(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    make_transaction(db, user, rent, "5000", date(2026, 7, 1), description="다이소")
    make_transaction(db, user, food, "5000", date(2026, 8, 1), description="다이소")
    make_transaction(db, user, food, "5000", date(2026, 8, 1), description="다이소 강남")

    [s] = transaction_service.memo_suggestions(db, "expense", "다이소 강", TODAY)
    assert s["description"] == "다이소 강남"
    [first, _] = transaction_service.memo_suggestions(db, "expense", "다이", TODAY)
    assert (first["description"], first["category_id"]) == ("다이소", food.id)
    assert _memos(db, "다이소") == [("다이소 강남", 1)]  # 다 적은 메모는 다시 권하지 않는다


def test_skips_other_types_old_rows_refunds_and_wildcards(seeded_db):
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    make_transaction(db, user, salary, "100", date(2026, 8, 1), description="편의점 포인트", type_="income")
    make_transaction(db, user, food, "100", date(2025, 8, 1), description="편의점 작년")
    original = make_transaction(db, user, food, "9000", date(2026, 8, 1), description="편의점 GS")
    transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("1000"), transaction_date=date(2026, 8, 2), description="편의점 환불"
    )
    make_transaction(db, user, food, "100", date(2026, 8, 1), description="할인50%")

    assert _memos(db, "편의점") == [("편의점 GS", 1)]
    assert _memos(db, "편의점", "income") == [("편의점 포인트", 1)]
    assert _memos(db, "%") == [("할인50%", 1)]
    assert _memos(db, "   ") == []


def test_memo_suggestions_api(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_transaction(db, user, food, "5000", frozen_today, description="스타벅스")

    resp = client.get("/api/v1/transactions/memo-suggestions", params={"type": "expense", "q": "스타"})

    assert resp.status_code == 200
    assert resp.json() == [{"description": "스타벅스", "category_id": food.id, "count": 1}]
    assert client.get("/api/v1/transactions/memo-suggestions", params={"type": "expense", "q": ""}).status_code == 422
