"""가게별 지출 — 메모를 가게 이름으로 묶는 기준, 환불·저축·사람 필터, 기간."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.services import merchant_spending_service, transaction_refund_service
from app.services.merchant_spending_service import merchant_label
from tests.factories import make_transaction, make_user

D = Decimal
DAY = date(2026, 9, 10)


def _items(db, months=1, **kwargs):
    out = merchant_spending_service.build(db, "2026-09", months, **kwargs)
    return {i["name"]: (i["amount"], i["count"]) for i in out["items"]}


@pytest.mark.parametrize(
    "memo,label",
    [
        ("넷플릭스 9월", "넷플릭스"),
        ("9월 관리비", "관리비"),
        ("관리비 9월분", "관리비"),
        ("스타벅스  강남점", "스타벅스"),
        ("홍콩 반점", "홍콩 반점"),  # 지점이 아니라 가게 종류
        ("롯데 백화점", "롯데 백화점"),
        ("집 본점", "집 본점"),  # 남는 이름이 한 글자
        ("GS25", "GS25"),
        ("9월", "9월"),  # 떼면 남는 게 없다
        ("1일1식", "1일1식"),
    ],
)
def test_merchant_label(memo, label):
    assert merchant_label(memo) == label


def test_groups_dates_branches_case_and_prefix(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for memo in ("스타벅스 강남점", "스타벅스 역삼점", "스타벅스강남R", "NETFLIX.COM", "netflix com"):
        make_transaction(db, user, food, "5000", DAY, description=memo)
    for memo in ("이마트 성수점", "이마트24", "쿠팡", "쿠팡이츠"):
        make_transaction(db, user, food, "3000", DAY, description=memo)

    items = _items(db)

    assert items["스타벅스"] == (D("15000"), 3)
    assert sorted(v for k, v in items.items() if k.lower().startswith("netflix")) == [(D("10000"), 2)]
    # 숫자가 이어지거나 이름이 두 글자면 다른 가게로 둔다
    assert {k: v for k, v in items.items() if v[0] == 3000} == {
        name: (D("3000"), 1) for name in ("이마트", "이마트24", "쿠팡", "쿠팡이츠")
    }


def test_refund_reduces_original_merchant_without_counting(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "50000", DAY, description="무신사")
    make_transaction(db, user, food, "10000", DAY, description="무신사")
    gone = make_transaction(db, user, food, "7000", DAY, description="올리브영")
    for tx, amount in ((original, "20000"), (gone, "7000")):
        transaction_refund_service.create_refund(
            db, tx.id, user_id=user.id, amount=D(amount), transaction_date=DAY, description="취소"
        )

    out = merchant_spending_service.build(db, "2026-09", 1)

    [item] = out["items"]  # 전액 환불한 가게는 나오지 않는다
    assert (item["name"], item["amount"], item["count"], item["average_amount"]) == ("무신사", D("40000"), 2, D("20000"))
    assert out["total_expense"] == D("40000")


def test_excludes_savings_and_income_and_reports_unlabeled(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    saving = Category(name="적금", type="fixed", color="#0ea5e9", is_savings=True)
    db.add(saving)
    db.commit()
    make_transaction(db, user, saving, "300000", DAY, description="적금")
    make_transaction(db, user, seeded_db["salary"], "3000000", DAY, description="월급", type_="income")
    make_transaction(db, user, food, "8000", DAY)
    make_transaction(db, user, food, "2000", DAY, description="  ")
    make_transaction(db, user, food, "5000", DAY, description="빵집")

    out = merchant_spending_service.build(db, "2026-09", 1)

    assert [i["name"] for i in out["items"]] == ["빵집"]
    assert (out["total_expense"], out["unlabeled_amount"], out["unlabeled_count"]) == (D("15000"), D("10000"), 2)


def test_period_and_owner(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    make_transaction(db, user, food, "1000", date(2025, 9, 30), description="시장")  # 12개월 밖
    make_transaction(db, user, food, "2000", date(2025, 10, 1), description="시장", owner_user_id=user.id)
    make_transaction(db, user, food, "4000", date(2026, 9, 30), description="시장", owner_user_id=spouse.id)
    make_transaction(db, user, food, "8000", date(2026, 9, 1), description="시장")
    make_transaction(db, user, food, "16000", date(2026, 10, 1), description="시장")

    assert _items(db) == {"시장": (D("12000"), 2)}
    assert _items(db, 12) == {"시장": (D("14000"), 3)}
    assert _items(db, 12, owner=user.id) == {"시장": (D("2000"), 1)}
    assert _items(db, 12, owner="shared") == {"시장": (D("8000"), 1)}


def test_limits_items_but_counts_all(seeded_db, monkeypatch):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    monkeypatch.setattr(merchant_spending_service, "MAX_ITEMS", 1)
    make_transaction(db, user, food, "1000", DAY, description="빵집")
    make_transaction(db, user, food, "2000", DAY, description="분식")

    out = merchant_spending_service.build(db, "2026-09", 1)

    assert ([i["name"] for i in out["items"]], out["merchant_count"]) == (["분식"], 2)
