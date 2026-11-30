"""메모 → 카테고리 추론(`transaction_import_inference`) 직접 테스트 — CSV 가져오기 흐름 테스트(`test_csv_and_accounts.py`)와
폼 제안 HTTP 테스트(`tests/api/test_transactions_api.py`)가 경로만 지나가는 분기를 단언한다."""
from datetime import date, timedelta
from decimal import Decimal

from app.models.category import Category
from app.services import transaction_service
from app.services.transaction_import_inference import (
    SUGGESTION_LOOKBACK_DAYS,
    MemoIndex,
    infer_category,
    suggest_category,
)

TODAY = date(2026, 7, 15)


def _category(cid: int, name: str, *, kind: str = "expense", active: bool = True) -> Category:
    return Category(id=cid, name=name, kind=kind, type="variable", color="#000000", sort_order=0, is_active=active)


def test_partial_match_tie_counts_only_eligible_history():
    """같은 길이의 학습 메모 둘이 걸리면 이력 건수로 고르는데, 비활성 카테고리 이력은 세지 않는다."""
    inactive, cafe, lunch = _category(1, "옛 카테고리", active=False), _category(2, "카페"), _category(3, "점심")
    index = MemoIndex()
    index.learn("expense", "카페", inactive.id, 10, date(2026, 1, 1))
    index.learn("expense", "카페", cafe.id, 1, date(2026, 1, 1))
    index.learn("expense", "점심", lunch.id, 3, date(2026, 1, 1))
    by_id = {c.id: c for c in (inactive, cafe, lunch)}

    assert infer_category(index, "expense", "카페점심", by_id) is lunch


def _tx(db, user, category, memo, tx_date, type_="expense"):
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=category.id, type_=type_, amount=Decimal("1000"),
        transaction_date=tx_date, description=memo,
    )


def test_suggest_short_memo_is_none(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    _tx(db, user, rent, "스타벅스", TODAY)
    assert suggest_category(db, "expense", "스", today=TODAY) is None
    assert suggest_category(db, "expense", " ", today=TODAY) is None


def test_suggest_history_beats_keyword_and_respects_lookback(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    _tx(db, user, rent, "스타벅스 역삼", TODAY - timedelta(days=SUGGESTION_LOOKBACK_DAYS))  # 경계 당일 — 포함
    _tx(db, user, rent, "쿠팡이츠 주문", TODAY - timedelta(days=SUGGESTION_LOOKBACK_DAYS + 1))  # 하루 넘음 — 제외

    category, source = suggest_category(db, "expense", "스타벅스 역삼", today=TODAY)
    assert (category.id, source) == (rent.id, "history")
    category, source = suggest_category(db, "expense", "쿠팡이츠 주문", today=TODAY)
    assert (category.name, source) == ("식비", "keyword")


def test_suggest_skips_savings_category_and_keyword_is_expense_only(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    savings = Category(name="저축/투자", type="fixed", color="#10b981", sort_order=0, is_savings=True)
    db.add(savings)
    db.commit()
    _tx(db, user, savings, "적금 이체", TODAY)

    assert suggest_category(db, "expense", "적금 이체", today=TODAY) is None
    assert suggest_category(db, "income", "쿠팡이츠 환급", today=TODAY) is None


def test_suggest_history_only_same_type(seeded_db):
    """수입 이력은 지출 제안에 쓰지 않는다(구분별 인덱스)."""
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    _tx(db, user, salary, "회사 정산", TODAY, type_="income")

    assert suggest_category(db, "expense", "회사 정산", today=TODAY) is None
    category, source = suggest_category(db, "income", "회사 정산", today=TODAY)
    assert (category.id, source) == (salary.id, "history")
