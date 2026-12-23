"""반복거래 회차가 주말·공휴일이면 다음·전 평일로 옮겨 적기(holiday_rule)."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.transaction import Transaction
from app.services import recurring_service
from app.utils.kr_holidays import holidays_in, is_business_day, shift_to_business_day


def _make(db, user, category, start: date, rule: str, **kwargs):
    return recurring_service.create_recurring(
        db, name="자동이체", category_id=category.id, amount=Decimal("100000"), frequency="monthly",
        start_date=start, created_by=user.id, holiday_rule=rule, **kwargs,
    )  # fmt: skip


def _posted(db, recurring) -> list[date]:
    rows = db.query(Transaction.transaction_date).filter(Transaction.recurring_expense_id == recurring.id)
    return sorted(day for (day,) in rows)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 8, 17), True),  # 광복절(토)의 대체공휴일
        (date(2025, 10, 8), True),  # 추석 연휴가 일요일과 겹친 대체공휴일
        (date(2025, 5, 6), True),  # 어린이날·부처님오신날이 같은 날 — 대체공휴일은 하루
        (date(2025, 5, 7), False),
        (date(2028, 10, 5), True),  # 추석이 개천절과 겹친 대체공휴일
        (date(2026, 5, 1), True),  # 노동절(2026년부터)
        (date(2025, 5, 1), False),
        (date(2026, 7, 17), True),  # 제헌절(2026년부터)
    ],
)
def test_holidays_include_substitutes_and_2026_amendment(day, expected):
    assert (day in holidays_in(day.year)) is expected


def test_shift_to_business_day_moves_past_weekends_and_holidays():
    # 2026-09-24~26 추석 연휴(목~토), 27일 일요일
    assert shift_to_business_day(date(2026, 9, 25), "next") == date(2026, 9, 28)
    assert shift_to_business_day(date(2026, 9, 25), "prev") == date(2026, 9, 23)
    assert shift_to_business_day(date(2026, 9, 25), "none") == date(2026, 9, 25)
    assert shift_to_business_day(date(2026, 9, 22), "next") == date(2026, 9, 22)  # 평일은 그대로
    # 음력 표 밖의 해도 주말·양력 공휴일은 본다
    assert not is_business_day(date(2045, 12, 25))
    assert is_business_day(date(2045, 12, 26))


def test_generate_waits_until_next_business_day(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # 2026-08-15(토) 광복절, 16일 일요일, 17일 대체공휴일 → 18일(화)
    recurring = _make(db, user, rent, date(2026, 8, 15), "next")
    assert recurring.next_post_date == date(2026, 8, 18)

    assert recurring_service.generate_due_transactions(db, today=date(2026, 8, 17)) == []
    created = recurring_service.generate_due_transactions(db, today=date(2026, 8, 18))
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 18))  # 다시 돌려도 한 번

    assert [tx.transaction_date for tx in created] == [date(2026, 8, 18)]
    assert _posted(db, recurring) == [date(2026, 8, 18)]
    db.refresh(recurring)
    assert recurring.next_due_date == date(2026, 9, 15)  # 다음 기한은 일정상의 날짜로 이어 간다


def test_generate_posts_on_previous_business_day_before_due(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = _make(db, user, rent, date(2026, 9, 25), "prev")  # 추석 당일 → 23일(수)

    assert recurring_service.generate_due_transactions(db, today=date(2026, 9, 22)) == []
    recurring_service.generate_due_transactions(db, today=date(2026, 9, 23))

    assert _posted(db, recurring) == [date(2026, 9, 23)]
    db.refresh(recurring)
    assert recurring.next_due_date == date(2026, 10, 25)
    assert recurring.next_post_date == date(2026, 10, 23)  # 10-25 일요일 → 금요일


def test_generate_catches_up_with_shifted_dates(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = _make(db, user, rent, date(2026, 8, 15), "next")

    recurring_service.generate_due_transactions(db, today=date(2026, 10, 20))

    # 8-15 → 8-18, 9-15(화) 그대로, 10-15(목) 그대로
    assert _posted(db, recurring) == [date(2026, 8, 18), date(2026, 9, 15), date(2026, 10, 15)]


def test_pending_and_calendar_use_post_dates(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # 10-31(토) → 다음 평일 11-02(월): 10월이 아니라 11월 회차로 보인다
    month_end = _make(db, user, rent, date(2026, 10, 31), "next")
    # 11-01(일) → 전 평일 10-30(금): 10월에 보인다
    first_day = _make(db, user, rent, date(2026, 11, 1), "prev")

    october = recurring_service.pending_occurrences(db, date(2026, 10, 1), date(2026, 10, 31))
    november = recurring_service.occurrences_in_range(db, date(2026, 11, 1), date(2026, 11, 30))

    assert [(r.id, days) for r, days in october] == [(first_day.id, [date(2026, 10, 30)])]
    assert (month_end.id, [date(2026, 11, 2), date(2026, 11, 30)]) in [(r.id, days) for r, days in november]

    recurring_service.generate_due_transactions(db, today=date(2026, 10, 30))
    assert recurring_service.pending_occurrences(db, date(2026, 10, 1), date(2026, 10, 31)) == []


def test_upcoming_sorts_by_post_date(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    later = _make(db, user, rent, date(2026, 8, 15), "next")  # 8-18에 적힌다
    sooner = _make(db, user, rent, date(2026, 8, 16), "none")  # 일요일이지만 그대로

    upcoming = recurring_service.upcoming(db, within_days=3, today=date(2026, 8, 15))

    assert [r.id for r in upcoming] == [sooner.id, later.id]


def test_create_counts_due_by_post_date_when_skipping_past(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # 오늘(8-17) 등록 — 8-15 회차는 8-18에 적히므로 아직 지나지 않았다
    shifted = _make(db, user, rent, date(2026, 8, 15), "next", first_due_from=date(2026, 8, 17))
    plain = _make(db, user, rent, date(2026, 8, 15), "none", first_due_from=date(2026, 8, 17))

    assert shifted.next_due_date == date(2026, 8, 15)
    assert plain.next_due_date == date(2026, 9, 15)


def test_schedule_change_after_posting_early_into_previous_month(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # 2027-01-01(신정) 회차는 전 평일 2026-12-31에 적힌다
    recurring = _make(db, user, rent, date(2027, 1, 1), "prev")
    recurring_service.generate_due_transactions(db, today=date(2026, 12, 31))
    assert _posted(db, recurring) == [date(2026, 12, 31)]

    # 1월분을 이미 적었으니 20일로 바꿔도 1월에 또 적지 않는다
    updated = recurring_service.update_recurring(db, recurring.id, today=date(2027, 1, 5), days_of_month=[20])

    assert updated.next_due_date == date(2027, 2, 20)

