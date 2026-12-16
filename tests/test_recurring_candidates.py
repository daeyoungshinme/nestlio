"""매달 손으로 적는 거래 → 반복거래 등록 후보."""

from datetime import date
from decimal import Decimal

from app.services import account_service, recurring_candidate_service, recurring_service
from tests.factories import make_transaction

D = Decimal
TODAY = date(2026, 7, 15)


def _monthly(db, user, category, memo, entries, **kw):
    for amount, day in entries:
        make_transaction(db, user, category, amount, day, description=memo, **kw)


def _names(db, today=TODAY):
    return [row["name"] for row in recurring_candidate_service.list_candidates(db, today)]


def test_fixed_amount_starts_next_month_when_already_recorded(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    account = account_service.create_account(db, "생활비", "bank", D("0"))
    for month in (5, 6, 7):
        make_transaction(
            db, user, rent, "800000", date(2026, month, 5), description=f"월세 {month}월",
            account_id=account.id, owner_user_id=user.id, tags=["집"],
        )

    [row] = recurring_candidate_service.list_candidates(db, TODAY)
    assert (row["name"], row["amount"], row["amount_varies"]) == ("월세", D("800000"), False)
    assert (row["day_of_month"], row["month_count"], row["start_date"]) == (5, 3, date(2026, 8, 5))
    assert (row["account_id"], row["owner_user_id"], [t.name for t in row["tags"]]) == (account.id, user.id, ["집"])


def test_not_yet_recorded_this_month_starts_this_month(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    # 25일이 주말이면 앞당겨 들어온다
    _monthly(
        db, user, salary, "월급",
        [("3000000", date(2026, 4, 24)), ("3000000", date(2026, 5, 25)), ("3000000", date(2026, 6, 25))], type_="income",
    )
    [row] = recurring_candidate_service.list_candidates(db, TODAY)
    assert (row["type"], row["day_of_month"], row["start_date"]) == ("income", 25, date(2026, 7, 25))


def test_varying_fixed_bill_uses_average_but_varying_spending_is_not_a_candidate(seeded_db):
    db, user, rent, food = (seeded_db[k] for k in ("db", "user", "rent", "food"))
    bills = [("180000", date(2026, 5, 10)), ("210000", date(2026, 6, 10)), ("150000", date(2026, 7, 10))]
    _monthly(db, user, rent, "관리비", bills)
    _monthly(db, user, food, "회식", bills)

    [row] = recurring_candidate_service.list_candidates(db, TODAY)
    assert (row["name"], row["amount"], row["amount_varies"]) == ("관리비", D("180000"), True)


def test_skips_irregular_frequent_and_stopped_payments(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _monthly(db, user, food, "두달뿐", [("9900", date(2026, 6, 3)), ("9900", date(2026, 7, 3))])
    _monthly(db, user, food, "날짜제각각", [("9900", date(2026, 5, 3)), ("9900", date(2026, 6, 15)), ("9900", date(2026, 7, 9))])
    _monthly(
        db, user, food, "자주",
        [("9900", date(2026, 5, 3)), ("9900", date(2026, 6, 3)), ("9900", date(2026, 7, 3)), ("9900", date(2026, 7, 4))],
    )
    _monthly(db, user, food, "끊김", [("9900", date(2026, m, 3)) for m in (4, 5, 6)])
    assert _names(db, date(2026, 8, 1)) == []
    assert _names(db) == ["끊김"]  # 6월까지 냈고 7월은 아직이면 이어지는 중


def test_month_end_dates_are_close(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _monthly(db, user, food, "구독", [("9900", date(2026, 4, 30)), ("9900", date(2026, 6, 1)), ("9900", date(2026, 7, 1))])
    assert _names(db) == ["구독"]


def test_registered_or_stopped_recurring_is_not_suggested_again(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _monthly(db, user, food, "넷플릭스", [("17000", date(2026, m, 3)) for m in (5, 6, 7)])
    _monthly(db, user, food, "정수기", [("29900", date(2026, m, 8)) for m in (5, 6, 7)])
    assert _names(db) == ["넷플릭스", "정수기"]

    stopped = recurring_service.create_recurring(db, "넷플릭스", food.id, D("13500"), "monthly", date(2026, 8, 3), user.id)
    recurring_service.deactivate_recurring(db, stopped.id)
    # 이름을 바꿔 등록해도 같은 카테고리·비슷한 금액이면 등록한 것으로 본다
    recurring_service.create_recurring(db, "코웨이 렌탈", food.id, D("29900"), "monthly", date(2026, 8, 8), user.id)
    assert _names(db) == []


def test_inactive_account_is_dropped(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "옛 통장", "bank", D("0"))
    _monthly(db, user, food, "구독", [("9900", date(2026, m, 3)) for m in (5, 6, 7)], account_id=account.id)
    account_service.deactivate_account(db, account.id)
    assert recurring_candidate_service.list_candidates(db, TODAY)[0]["account_id"] is None


def test_candidate_api_can_be_registered_as_is(client, seeded_db, frozen_today):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _monthly(db, user, food, "구독", [("9900", date(2026, m, 3)) for m in (5, 6, 7)], tags=["OTT"])

    [row] = client.get("/api/v1/recurring/candidates").json()
    assert row["tags"][0]["name"] == "OTT"
    payload = {k: row[k] for k in ("name", "type", "category_id", "amount", "amount_varies", "start_date")}
    created = client.post(
        "/api/v1/recurring", json={**payload, "frequency": "monthly", "days_of_month": [row["day_of_month"]]}
    )
    assert created.status_code == 201
    assert created.json()["next_due_date"] == "2026-08-03"
    assert client.get("/api/v1/recurring/candidates").json() == []
