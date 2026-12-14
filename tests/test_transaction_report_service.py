"""transaction_report_service 전용 — 기본 합계·분류는 test_transaction_service.py, 환불 음수는
test_transaction_refund_service.py가 본다. 여기는 가계부 목록 필터와 같은 의미여야 하는 합계 필터."""

from datetime import date
from decimal import Decimal

from app.services import transaction_refund_service, transaction_report_service, transaction_service
from tests.factories import make_transaction, make_user

AUG = (date(2026, 8, 1), date(2026, 8, 31))


def test_period_totals_filters_match_transaction_list(seeded_db):
    """목록 아래 합계는 같은 필터의 목록과 같은 집합을 더한다 — 필터마다 목록 금액 합과 대조한다."""
    db, me, food, rent, salary = (seeded_db[k] for k in ("db", "user", "food", "rent", "salary"))
    spouse = make_user(db)
    make_transaction(db, me, food, "10000")
    make_transaction(db, spouse, food, "20000")
    make_transaction(db, me, rent, "500000")
    make_transaction(db, spouse, salary, "3000000", type_="income")

    for filters, expense, income in (
        ({"category_id": food.id}, "30000", "0"),
        ({"type_": "income"}, "0", "3000000"),
        ({"user_id": spouse.id}, "20000", "3000000"),
        ({"category_id": food.id, "user_id": me.id}, "10000", "0"),
    ):
        totals = transaction_report_service.period_totals(db, *AUG, **filters)
        listed = transaction_service.list_transactions(db, *AUG, **filters)
        assert (totals["expense"], totals["income"]) == (Decimal(expense), Decimal(income)), filters
        assert sum(t.amount for t in listed) == Decimal(expense) + Decimal(income), filters


def test_new_list_filters_match_between_list_and_totals(seeded_db):
    """쓴 사람·계좌·카드·금액(절댓값)·출처 필터도 목록과 합계가 같은 집합을 본다."""
    from app.services import account_service, card_service, transaction_refund_service

    db, me, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    spouse = make_user(db)
    account = account_service.create_account(db, name="생활비", account_type="checking", initial_balance=Decimal("0"))
    card = card_service.create_card(db, name="체크", card_type="debit", payment_account_id=account.id)
    by_card = make_transaction(db, me, food, "12000", card_id=card.id, owner_user_id=me.id)
    make_transaction(db, me, food, "3000", account_id=account.id)  # 공통, 계좌 직접
    make_transaction(db, spouse, rent, "500000", owner_user_id=spouse.id)
    transaction_refund_service.create_refund(
        db, by_card.id, user_id=me.id, amount=Decimal("2000"), transaction_date=date(2026, 8, 3)
    )

    for filters, expense in (
        ({"owner": spouse.id}, "500000"),
        ({"owner": "shared"}, "3000"),  # 환불은 원 거래의 쓴 사람(me)을 따라간다
        ({"account_id": account.id}, "13000"),  # 카드 결제계좌로 빠진 거래·환불 포함
        ({"card_id": card.id}, "10000"),
        ({"min_amount": Decimal("2000"), "max_amount": Decimal("12000")}, "13000"),  # 환불 2,000도 절댓값으로 걸림
        ({"source": "recurring"}, "0"),
        ({"source": "manual", "owner": me.id}, "10000"),
    ):
        totals = transaction_report_service.period_totals(db, *AUG, **filters)
        listed = transaction_service.list_transactions(db, *AUG, **filters)
        assert totals["expense"] == Decimal(expense), filters
        assert sum(t.amount for t in listed) == Decimal(expense), filters


def test_search_without_period_caps_items_but_totals_count_everything(seeded_db, monkeypatch):
    db, me, food = (seeded_db[k] for k in ("db", "user", "food"))
    monkeypatch.setattr(transaction_service, "SEARCH_ALL_LIMIT", 2)
    for day in (1, 2, 3):
        make_transaction(db, me, food, "1000", date(2025, 3, day), description="커피")

    result = transaction_service.list_with_totals(db, date(2026, 8, 15), q="커피")
    assert result["truncated"] is True
    assert [t.transaction_date.day for t in result["items"]] == [3, 2]  # 최근 것부터
    assert result["totals"]["expense"] == Decimal("3000")

    # 기간을 주면 상한 없이 그 기간 전부
    month = transaction_service.list_with_totals(db, date(2026, 8, 15), date(2025, 3, 1), date(2025, 3, 31), q="커피")
    assert month["truncated"] is False and len(month["items"]) == 3


def test_search_without_period_filters_savings_and_category_type_before_cap(seeded_db, monkeypatch):
    """전체 기간 검색은 최근 N건으로 자르기 **전에** 저축 구분·카테고리 유형을 걸러야 한다 — 화면이 자른 뒤 거르면
    최근 저축 거래가 상한을 채워 오래된 지출이 사라졌다."""
    from app.models.category import Category

    db, me, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    savings_cat = Category(name="적금 커피", type="fixed", color="#000", sort_order=0, is_savings=True)
    db.add(savings_cat)
    db.commit()
    monkeypatch.setattr(transaction_service, "SEARCH_ALL_LIMIT", 2)
    make_transaction(db, me, food, "1000", date(2025, 1, 5), description="커피")
    make_transaction(db, me, rent, "2000", date(2025, 1, 6), description="커피")
    for day in (1, 2, 3):
        make_transaction(db, me, savings_cat, "5000", date(2026, 3, day), description="커피")
    today = date(2026, 8, 15)

    expense = transaction_service.list_with_totals(db, today, q="커피", type_="expense", savings=False)
    assert [t.amount for t in expense["items"]] == [Decimal("2000"), Decimal("1000")]
    assert expense["truncated"] is False

    variable = transaction_service.list_with_totals(db, today, q="커피", type_="expense", category_type="variable")
    assert [t.amount for t in variable["items"]] == [Decimal("1000")]
    assert variable["totals"]["expense"] == Decimal("1000")

    savings = transaction_service.list_with_totals(db, today, q="커피", savings=True)
    assert {t.category_id for t in savings["items"]} == {savings_cat.id}
    assert savings["truncated"] is True


def test_tag_filter_and_search_by_tag_name_match_list_and_totals(seeded_db):
    """태그 필터와 태그 이름 검색(앞의 #은 떼고)도 목록과 합계가 같은 집합을 본다 — 태그가 여럿인 거래도 한 번만."""
    db, me, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    trip = make_transaction(db, me, food, "10000", tags=["제주여행", "가족"])
    make_transaction(db, me, rent, "500000", description="여행 아님", tags=["가족"])
    make_transaction(db, me, food, "3000")
    trip_id = next(t.id for t in trip.tags if t.name == "제주여행")

    for filters, expense in (
        ({"tag_id": trip_id}, "10000"),
        ({"q": "#제주"}, "10000"),
        ({"q": "가족"}, "510000"),
        ({"q": "여행"}, "510000"),  # 태그 이름과 메모 둘 다에 걸린다
    ):
        totals = transaction_report_service.period_totals(db, *AUG, **filters)
        listed = transaction_service.list_transactions(db, *AUG, **filters)
        assert totals["expense"] == Decimal(expense), filters
        assert sum(t.amount for t in listed) == Decimal(expense), filters


def test_search_by_amount_finds_same_amount_across_all_time(seeded_db):
    """명세서의 "35,000원"이 언제 무엇이었는지 — 메모를 몰라도 전체 기간에서 찾는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old = make_transaction(db, user, food, "35000", date(2025, 3, 2), description="미용실")
    make_transaction(db, user, food, "350000", date(2026, 8, 3), description="가전")
    transaction_refund_service.create_refund(
        db, old.id, user_id=user.id, amount=Decimal("35000"), transaction_date=date(2025, 3, 5)
    )
    make_transaction(db, user, food, "100", date(2026, 8, 4), description="주문번호 35000")

    def found(q):
        result = transaction_service.list_with_totals(db, date(2026, 8, 15), q=q)
        return [(t.transaction_date.isoformat(), t.amount) for t in result["items"]]

    same_amount = [("2025-03-05", Decimal("-35000")), ("2025-03-02", Decimal("35000"))]
    assert found("35,000원") == found("3만5천원") == found("3.5만") == same_amount
    assert found("35000") == [("2026-08-04", Decimal("100")), *same_amount]
    assert found("35,000") and found("미용실")  # 금액이 아닌 말은 그대로
