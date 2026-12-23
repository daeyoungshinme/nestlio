"""두 번 적은 내역 찾기 — 후보 기준, 짝짓기, 버릇 제외, "둘 다 맞아요"."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.duplicate_dismissal import DuplicateDismissal
from app.models.transaction import Transaction
from app.services import card_service, recurring_service, transaction_duplicate_service, transaction_service
from tests.factories import make_transaction, make_user

TODAY = date(2026, 8, 31)
DAY = date(2026, 8, 10)


def _reasons(db):
    pairs, total = transaction_duplicate_service.find_pairs(db, today=TODAY)
    assert total == len(pairs)
    return [(p.reason, p.first.id, p.second.id) for p in pairs]


def test_manual_entry_and_imported_card_row_are_paired_even_with_different_memo(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    typed = make_transaction(db, user, food, "12000", DAY, description="점심")
    imported = make_transaction(
        db, user, food, "12000", DAY + timedelta(days=1), description="김밥천국", source="import"
    )
    make_transaction(db, user, food, "12000", DAY + timedelta(days=3), description="김밥천국", source="import")  # 너무 멀다
    make_transaction(db, user, food, "12500", DAY, description="김밥천국", source="import")  # 금액이 다르다

    assert _reasons(db) == [("imported", typed.id, imported.id)]


def test_recurring_entry_allows_weekend_shift(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    auto = make_transaction(db, user, rent, "700000", DAY, description="월세", source="recurring")
    bank = make_transaction(db, user, rent, "700000", DAY + timedelta(days=3), description="이체 홍길동", source="import")

    assert _reasons(db) == [("recurring", auto.id, bank.id)]


def test_both_spouses_recording_same_day(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    a = make_transaction(db, user, food, "45000", DAY, description="저녁")
    b = make_transaction(db, spouse, food, "45000", DAY, description="고깃집")
    make_transaction(db, spouse, food, "30000", DAY, description="빵집")
    make_transaction(db, user, food, "30000", DAY + timedelta(days=1), description="마트")  # 다음 날이고 메모도 다르다

    assert _reasons(db) == [("both_recorded", a.id, b.id)]


def test_same_person_needs_similar_memo_and_blank_memos_need_same_category(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    make_transaction(db, user, food, "5000", DAY, description="커피")
    make_transaction(db, user, food, "5000", DAY, description="주차")
    make_transaction(db, user, food, "6000", DAY)
    make_transaction(db, user, rent, "6000", DAY)
    a = make_transaction(db, user, food, "7000", DAY)
    b = make_transaction(db, user, food, "7000", DAY)

    assert _reasons(db) == [("similar_memo", a.id, b.id)]


def test_different_cards_types_and_two_imports_are_not_duplicates(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    mine = card_service.create_card(db, "내 카드", "credit", None)
    other = card_service.create_card(db, "다른 카드", "credit", None)
    make_transaction(db, user, food, "9000", DAY, card_id=mine.id)
    make_transaction(db, user, food, "9000", DAY, card_id=other.id, source="import")
    make_transaction(db, user, food, "8000", DAY, description="편의점", source="import")
    make_transaction(db, user, food, "8000", DAY, description="편의점", source="import")
    make_transaction(db, user, food, "7000", DAY, description="용돈")
    make_transaction(db, user, seeded_db["salary"], "7000", DAY, description="용돈", type_="income", source="import")

    assert _reasons(db) == []


def test_habitual_same_day_pairs_are_not_asked_but_imported_ones_are(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    for offset in range(0, 15, 5):  # 사흘 왕복 버스
        for _ in range(2):
            make_transaction(db, user, food, "1500", DAY + timedelta(days=offset), description="버스")
    assert _reasons(db) == []

    for offset in range(0, 15, 5):
        make_transaction(db, user, food, "3300", DAY + timedelta(days=offset), description="커피")
        make_transaction(db, user, food, "3300", DAY + timedelta(days=offset), description="카페", source="import")
    assert [r for r, _, _ in _reasons(db)] == ["imported"] * 3


def test_each_transaction_is_in_one_pair_and_next_pair_appears_after_delete(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    a = make_transaction(db, user, food, "20000", DAY, description="마트")
    b = make_transaction(db, spouse, food, "20000", DAY, description="장보기")
    c = make_transaction(db, user, food, "20000", DAY, description="이마트 성수", source="import")

    # 메모가 비슷한 쪽과 먼저 짝이 된다
    assert _reasons(db) == [("imported", a.id, c.id)]
    transaction_service.delete_transaction(db, c.id)
    assert _reasons(db) == [("both_recorded", a.id, b.id)]


def test_old_and_refund_rows_are_ignored(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old = TODAY - timedelta(days=transaction_duplicate_service.LOOKBACK_DAYS + 1)
    for source in ("manual", "import"):
        make_transaction(db, user, food, "11000", old, source=source)
        db.add(
            Transaction(
                user_id=user.id, category_id=food.id, type="expense", amount=-5000, transaction_date=DAY, source=source
            )
        )
    db.commit()

    assert _reasons(db) == []


def test_dismissed_pair_is_not_asked_again_and_record_goes_with_transaction(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    a = make_transaction(db, user, food, "12000", DAY, description="점심")
    b = make_transaction(db, user, food, "12000", DAY, description="김밥천국", source="import")

    transaction_duplicate_service.dismiss(db, b.id, a.id)  # 순서는 상관없다
    transaction_duplicate_service.dismiss(db, a.id, b.id)  # 이미 넘긴 쌍
    assert _reasons(db) == []
    assert db.query(DuplicateDismissal).count() == 1

    with pytest.raises(transaction_duplicate_service.DuplicateTransactionNotFoundError):
        transaction_duplicate_service.dismiss(db, a.id, 99999)
    with pytest.raises(transaction_duplicate_service.InvalidDuplicatePairError):
        transaction_duplicate_service.dismiss(db, a.id, a.id)

    transaction_service.delete_transaction(db, b.id)
    db.expire_all()
    assert db.query(DuplicateDismissal).count() == 0


def test_total_counts_beyond_shown_limit(seeded_db, monkeypatch):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    monkeypatch.setattr(transaction_duplicate_service, "MAX_PAIRS", 1)
    for amount, day in (("1000", DAY), ("2000", DAY + timedelta(days=1))):
        for source in ("manual", "import"):
            make_transaction(db, user, food, amount, day, source=source)

    pairs, total = transaction_duplicate_service.find_pairs(db, today=TODAY)

    assert (len(pairs), total) == (1, 2)
    assert pairs[0].first.amount == 2000  # 최근 것부터


def _pair_for(db, tx):
    pair = transaction_duplicate_service.find_for(db, tx.id, today=TODAY)
    return pair and (pair.reason, pair.first.id, pair.second.id)


def test_find_for_returns_closest_pair_of_that_transaction(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    make_transaction(db, spouse, food, "45000", DAY, description="저녁")
    near = make_transaction(db, spouse, food, "45000", DAY, description="고깃집 본점")
    other = make_transaction(db, user, food, "9000", DAY, description="커피")
    new = make_transaction(db, user, food, "45000", DAY, description="고깃집")

    assert _pair_for(db, new) == ("both_recorded", near.id, new.id)  # 메모가 비슷한 쪽
    assert _pair_for(db, other) is None

    with pytest.raises(transaction_duplicate_service.DuplicateTransactionNotFoundError):
        transaction_duplicate_service.find_for(db, 99999, today=TODAY)


def test_find_for_skips_dismissed_and_habitual_pairs(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    a = make_transaction(db, spouse, food, "45000", DAY)
    b = make_transaction(db, user, food, "45000", DAY)
    transaction_duplicate_service.dismiss(db, a.id, b.id)
    assert _pair_for(db, b) is None

    results = []
    for offset in range(3):  # 부부가 각자 내는 출근 버스비 — 사흘째부터는 묻지 않는다
        day = DAY + timedelta(days=offset)
        make_transaction(db, spouse, food, "1500", day, description="버스")
        results.append(_pair_for(db, make_transaction(db, user, food, "1500", day, description="지하철")) is not None)
    assert results == [True, True, False]


def _recurring(db, user, category, name, amount, due, **kw):
    return recurring_service.create_recurring(
        db, name, category.id, Decimal(amount), kw.pop("frequency", "monthly"), due, user.id, **kw
    )


def _upcoming(db, tx):
    found = transaction_duplicate_service.find_upcoming_recurring(db, tx.id)
    return found and found.name


def test_upcoming_recurring_matches_amount_or_name(seeded_db):
    db, user, food, rent = (seeded_db[k] for k in ("db", "user", "food", "rent"))
    _recurring(db, user, rent, "월세", "800000", date(2026, 8, 15))
    _recurring(db, user, rent, "관리비", "200000", date(2026, 8, 16), amount_varies=True)

    def paid(category, amount, day, memo=None, **kw):
        return _upcoming(db, make_transaction(db, user, category, amount, date(2026, 8, day), description=memo, **kw))

    assert paid(rent, "800000", 12) == "월세"  # 메모가 없어도 같은 카테고리·같은 금액
    assert paid(food, "230000", 14, "8월 관리비") == "관리비"  # 금액이 매번 다른 것은 이름으로
    assert paid(food, "800000", 12, "가전") is None
    assert paid(rent, "400000", 12, "월세 보증금 일부") is None  # 이름만 같고 금액이 크게 다름
    assert paid(rent, "800000", 7) is None  # 예정일과 8일 차이
    assert paid(rent, "800000", 12, source="import") is None


def test_upcoming_recurring_weekly_window_is_narrow_and_ignores_stopped(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    weekly = _recurring(db, user, food, "수영", "15000", date(2026, 8, 15), frequency="weekly")
    assert _upcoming(db, make_transaction(db, user, food, "15000", date(2026, 8, 11))) is None
    tx = make_transaction(db, user, food, "15000", date(2026, 8, 13))
    assert _upcoming(db, tx) == "수영"
    recurring_service.deactivate_recurring(db, weekly.id)
    assert _upcoming(db, tx) is None
    with pytest.raises(transaction_duplicate_service.DuplicateTransactionNotFoundError):
        transaction_duplicate_service.find_upcoming_recurring(db, 99999)


def test_upcoming_recurring_tells_shifted_post_date_and_matches_by_it(client, seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # 8-15(토) 광복절 → 8-18(화)에 적힌다. 8-21에 낸 돈은 예정일(8-15)과 6일이지만 적힐 날과 사흘이라 같은 돈으로 본다
    bill = _recurring(db, user, rent, "카드값", "300000", date(2026, 8, 15), holiday_rule="next")
    tx = make_transaction(db, user, rent, "300000", date(2026, 8, 21))

    body = client.get(f"/api/v1/transactions/{tx.id}/upcoming-recurring").json()

    assert body == {"recurring_id": bill.id, "name": "카드값", "due_date": "2026-08-15", "post_date": "2026-08-18"}
    late = make_transaction(db, user, rent, "300000", date(2026, 8, 25))  # 적힐 날과 7일, 예정일과는 10일
    assert _upcoming(db, late) == "카드값"


def test_upcoming_recurring_api_then_skip(client, seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _recurring(db, user, rent, "월세", "800000", date(2026, 8, 15))
    tx = make_transaction(db, user, rent, "800000", date(2026, 8, 13))
    url = f"/api/v1/transactions/{tx.id}/upcoming-recurring"

    assert client.get(url).json() == {
        "recurring_id": bill.id, "name": "월세", "due_date": "2026-08-15", "post_date": "2026-08-15",
    }  # fmt: skip
    assert client.post(f"/api/v1/recurring/{bill.id}/skip-next", json={"due_date": "2026-08-15"}).status_code == 200
    assert client.get(url).json() is None
    assert client.get("/api/v1/transactions/99999/upcoming-recurring").status_code == 404


def test_import_reports_upcoming_recurring_once_each(client, seeded_db):
    db, user, rent, food = (seeded_db[k] for k in ("db", "user", "rent", "food"))
    bill = _recurring(db, user, rent, "월세", "800000", date(2026, 8, 15))
    _recurring(db, user, food, "우유", "30000", date(2026, 9, 1))
    csv_text = (
        "날짜,구분,카테고리,금액,메모\n"
        f"2026-08-10,지출,{rent.name},800000,이사 비용\n"
        f"2026-08-13,지출,{rent.name},800000,김임대\n"
        f"2026-08-13,지출,{food.name},12000,점심\n"
    )

    def upload():
        resp = client.post("/api/v1/transactions/import", files={"file": ("a.csv", csv_text.encode(), "text/csv")})
        assert resp.status_code == 200
        return resp.json()["upcoming_recurring"]

    # 예정일에 더 가까운 한 건만, 예정일이 먼 반복거래는 빼고
    assert upload() == [
        {
            "recurring_id": bill.id, "name": "월세", "due_date": "2026-08-15", "post_date": "2026-08-15",
            "transaction_date": "2026-08-13", "description": "김임대", "amount": "800000",
        }
    ]
    assert upload() == []  # 다시 올리면 새로 만든 거래가 없다
