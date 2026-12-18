from datetime import date
from decimal import Decimal

import pytest

from app.errors import PartialFailureError
from app.models.transaction import Transaction
from app.services import recurring_service, transaction_service
from app.utils.dates import advance_due_date, advance_recurring_date


def test_advance_due_date_monthly_clamps_and_self_corrects():
    # Jan 31 -> Feb has only 28 days in 2026 (not a leap year) -> clamps to 28
    assert advance_due_date(date(2026, 1, 31), "monthly", 31) == date(2026, 2, 28)
    # From the clamped Feb 28, the *next* month (March, 31 days) should recover day 31,
    # because day_of_month (31) is tracked independently rather than drifting off d.day.
    assert advance_due_date(date(2026, 2, 28), "monthly", 31) == date(2026, 3, 31)


def test_advance_due_date_yearly_handles_leap_day():
    # 2028 is a leap year, 2029 is not -> Feb 29 clamps to Feb 28
    assert advance_due_date(date(2028, 2, 29), "yearly", 29) == date(2029, 2, 28)


def test_advance_due_date_weekly():
    assert advance_due_date(date(2026, 7, 1), "weekly", None) == date(2026, 7, 8)


def test_advance_recurring_date_moves_to_next_day_within_same_month():
    assert advance_recurring_date(date(2026, 7, 5), "monthly", 5, [5, 25]) == date(2026, 7, 25)


def test_advance_recurring_date_rolls_over_to_next_month():
    assert advance_recurring_date(date(2026, 7, 25), "monthly", 5, [5, 25]) == date(2026, 8, 5)


def test_advance_recurring_date_clamps_at_month_end():
    # Feb 2026 has 28 days - day 31 clamps down, so it's not "later" than the 28th we start from
    assert advance_recurring_date(date(2026, 2, 28), "monthly", 5, [5, 31]) == date(2026, 3, 5)


def test_advance_recurring_date_without_days_of_month_falls_back():
    assert advance_recurring_date(date(2026, 7, 1), "monthly", 15, None) == advance_due_date(
        date(2026, 7, 1), "monthly", 15
    )


def test_update_recurring_changes_fields_and_returns_none_for_missing(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )

    updated = recurring_service.update_recurring(db, recurring.id, name="월세(인상)", amount=Decimal("850000"))

    assert updated.name == "월세(인상)"
    assert updated.amount == Decimal("850000")
    assert recurring_service.update_recurring(db, -1, name="없음") is None


def test_occurrences_in_range_includes_only_active_items_within_window(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    in_range = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    out_of_range = recurring_service.create_recurring(
        db, name="보험료", category_id=rent.id, amount=Decimal("50000"),
        frequency="monthly", start_date=date(2026, 8, 1), created_by=user.id,
    )
    inactive = recurring_service.create_recurring(
        db, name="넷플릭스", category_id=rent.id, amount=Decimal("17000"),
        frequency="monthly", start_date=date(2026, 7, 10), created_by=user.id,
    )
    recurring_service.deactivate_recurring(db, inactive.id)

    due = recurring_service.occurrences_in_range(db, date(2026, 7, 1), date(2026, 7, 31))

    assert [(r.id, dates) for r, dates in due] == [(in_range.id, [date(2026, 7, 5)])]
    assert out_of_range.id not in [r.id for r, _ in due]


def test_occurrences_in_range_shows_later_months_and_every_occurrence(seeded_db):
    """다음 기한이 이번 달이어도 다음 달 캘린더에 그 달 회차가 보이고, 한 달에 여러 번 나가면 모두 보인다.
    다음 기한 전 날짜(이미 만들었거나 건너뛴 회차)와 종료일 뒤는 빠진다."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    monthly = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 25), created_by=user.id,
    )
    weekly = recurring_service.create_recurring(
        db, name="학원", category_id=rent.id, amount=Decimal("50000"),
        frequency="weekly", start_date=date(2026, 7, 29), end_date=date(2026, 8, 20), created_by=user.id,
    )
    twice = recurring_service.create_recurring(
        db, name="용돈", category_id=rent.id, amount=Decimal("100000"), frequency="monthly",
        start_date=date(2026, 7, 1), days_of_month=[1, 15], created_by=user.id,
    )
    twice.next_due_date = date(2026, 8, 15)  # 8/1 회차는 이미 만들었다
    db.commit()

    due = dict(recurring_service.occurrences_in_range(db, date(2026, 8, 1), date(2026, 8, 31)))

    assert due[monthly] == [date(2026, 8, 25)]
    assert due[weekly] == [date(2026, 8, 5), date(2026, 8, 12), date(2026, 8, 19)]
    assert due[twice] == [date(2026, 8, 15)]


def test_generate_due_transactions_creates_one_and_rolls_forward(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db,
        name="월세",
        category_id=rent.id,
        amount=Decimal("800000"),
        frequency="monthly",
        start_date=date(2026, 7, 1),
        created_by=user.id,
    )

    created = recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))

    assert len(created) == 1
    assert created[0].amount == Decimal("800000")
    assert created[0].recurring_expense_id == recurring.id
    db.refresh(recurring)
    assert recurring.next_due_date == date(2026, 8, 1)


def test_generate_due_transactions_is_idempotent_on_rerun(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db,
        name="월세",
        category_id=rent.id,
        amount=Decimal("800000"),
        frequency="monthly",
        start_date=date(2026, 7, 1),
        created_by=user.id,
    )

    recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))
    recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))  # rerun same day

    count = db.query(Transaction).filter(Transaction.description == "월세").count()
    assert count == 1


def test_generate_due_transactions_later_failure_does_not_repost_earlier_item(seeded_db):
    """앞 항목의 거래와 기한 전진은 함께 커밋돼야 한다 — 뒤 항목 실패의 rollback이 앞 항목의
    기한 전진만 되돌리면 다음 실행에서 같은 기한이 이중 기장된다."""
    from unittest.mock import patch

    from app.services import transaction_service

    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    for name in ("월세", "관리비"):
        recurring_service.create_recurring(
            db, name=name, category_id=rent.id, amount=Decimal("100"),
            frequency="monthly", start_date=date(2026, 7, 1), created_by=user.id,
        )

    real_create = transaction_service.create_transaction

    def fail_for_second(db_, **kwargs):
        if kwargs["description"] == "관리비":
            raise RuntimeError("boom")
        return real_create(db_, **kwargs)

    with (
        patch("app.services.recurring_service.create_transaction", side_effect=fail_for_second),
        pytest.raises(PartialFailureError, match="1건 실패, 1건 처리"),
    ):
        recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))
    recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))  # 다음 실행(재시도)

    posted = [t.description for t in db.query(Transaction).order_by(Transaction.id).all()]
    assert sorted(posted) == ["관리비", "월세"]


def test_generate_due_transactions_catches_up_multiple_missed_periods(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db,
        name="월세",
        category_id=rent.id,
        amount=Decimal("800000"),
        frequency="monthly",
        start_date=date(2026, 5, 1),
        created_by=user.id,
    )

    # app was "off" for a while; first check happens on Jul 1, three periods overdue (May, Jun, Jul)
    created = recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))

    assert len(created) == 3
    assert [tx.transaction_date for tx in created] == [date(2026, 5, 1), date(2026, 6, 1), date(2026, 7, 1)]


def test_create_recurring_income_generates_income_transaction(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    recurring_service.create_recurring(
        db,
        name="월급",
        category_id=salary.id,
        amount=Decimal("3000000"),
        frequency="monthly",
        start_date=date(2026, 7, 25),
        created_by=user.id,
        type_="income",
    )

    created = recurring_service.generate_due_transactions(db, today=date(2026, 7, 25))

    assert len(created) == 1
    assert created[0].type == "income"
    assert created[0].amount == Decimal("3000000")


def test_create_recurring_with_days_of_month_sets_first_occurrence_on_or_after_start(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    # start_date's day (10th) isn't in the list -> first eligible day is the 25th, same month
    recurring = recurring_service.create_recurring(
        db, name="적금", category_id=rent.id, amount=Decimal("100000"),
        frequency="monthly", start_date=date(2026, 7, 10), created_by=user.id,
        days_of_month=[5, 25],
    )

    assert recurring.next_due_date == date(2026, 7, 25)
    assert recurring.day_of_month == 5


def test_reactivate_recurring_advances_next_due_date_past_dormant_period(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 1), created_by=user.id,
    )
    recurring_service.deactivate_recurring(db, recurring.id)

    # dormant for 3+ months; reactivating on Oct 15 should skip the missed Jul/Aug/Sep/Oct
    # occurrences rather than letting generate_due_transactions create a backlog of them.
    reactivated = recurring_service.reactivate_recurring(db, recurring.id, today=date(2026, 10, 15))

    assert reactivated.is_active is True
    assert reactivated.next_due_date == date(2026, 11, 1)
    assert reactivated.next_due_date >= date(2026, 10, 15)

    created = recurring_service.generate_due_transactions(db, today=date(2026, 10, 15))
    assert created == []


def test_update_recurring_schedule_change_recomputes_next_due_date(seeded_db):
    """매달 25일 -> 5일로 바꿨는데 다음 기한이 이번 달 25일로 남아 한 번 더 생성되던 문제."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="관리비", category_id=rent.id, amount=Decimal("100000"),
        frequency="monthly", start_date=date(2026, 6, 25), created_by=user.id,
    )
    recurring_service.generate_due_transactions(db, today=date(2026, 6, 25))
    assert recurring.next_due_date == date(2026, 7, 25)

    updated = recurring_service.update_recurring(
        db, recurring.id, today=date(2026, 7, 10), start_date=date(2026, 6, 5), days_of_month=[5]
    )

    assert updated.next_due_date == date(2026, 8, 5)  # 7/5는 이미 지났다 — 소급 생성하지 않는다


def test_update_recurring_moving_start_into_future_moves_next_due_date(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="보험", category_id=rent.id, amount=Decimal("50000"),
        frequency="monthly", start_date=date(2026, 7, 20), created_by=user.id,
    )

    updated = recurring_service.update_recurring(db, recurring.id, today=date(2026, 7, 10), start_date=date(2026, 9, 1))

    assert updated.next_due_date == date(2026, 9, 1)


def test_update_recurring_schedule_change_skips_due_date_already_generated_today(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="통신비", category_id=rent.id, amount=Decimal("60000"),
        frequency="monthly", start_date=date(2026, 7, 10), created_by=user.id,
    )
    recurring_service.generate_due_transactions(db, today=date(2026, 7, 10))

    updated = recurring_service.update_recurring(db, recurring.id, today=date(2026, 7, 10), days_of_month=[10, 20])

    assert updated.next_due_date == date(2026, 7, 20)  # 오늘(7/10) 이미 만든 기한은 건너뛴다


def test_update_recurring_without_schedule_change_keeps_next_due_date(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )
    # 수정 폼은 모든 칸을 보낸다 — 값이 같으면 일정 변경이 아니다
    updated = recurring_service.update_recurring(
        db, recurring.id, today=date(2026, 8, 20), amount=Decimal("1"), start_date=date(2026, 7, 5), frequency="monthly"
    )
    assert updated.next_due_date == date(2026, 7, 5)


def test_reactivate_recurring_past_end_date_is_conflict(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="할부", category_id=rent.id, amount=Decimal("100000"),
        frequency="monthly", start_date=date(2026, 1, 1), end_date=date(2026, 6, 1), created_by=user.id,
    )
    recurring_service.deactivate_recurring(db, recurring.id)

    with pytest.raises(recurring_service.RecurringEndedError):
        recurring_service.reactivate_recurring(db, recurring.id, today=date(2026, 7, 15))
    db.refresh(recurring)
    assert recurring.is_active is False


def test_reactivate_recurring_returns_none_for_missing(seeded_db):
    db = seeded_db["db"]
    assert recurring_service.reactivate_recurring(db, -1) is None


def test_generate_due_transactions_with_multiple_days_of_month(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db, name="공과금", category_id=rent.id, amount=Decimal("50000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
        days_of_month=[5, 25],
    )

    created = recurring_service.generate_due_transactions(db, today=date(2026, 7, 25))

    assert [tx.transaction_date for tx in created] == [date(2026, 7, 5), date(2026, 7, 25)]


def test_recurring_turns_off_right_after_its_last_occurrence(seeded_db):
    # 종료일(11-30) 전 마지막 회차(11-25)를 만든 뒤 다음 기한(12-25)이 예정 목록·캘린더에 남지 않아야 한다.
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency="monthly",
        start_date=date(2026, 11, 25), end_date=date(2026, 11, 30), created_by=user.id,
    )

    created = recurring_service.generate_due_transactions(db, today=date(2026, 11, 25))

    assert len(created) == 1
    db.refresh(recurring)
    assert recurring.is_active is False


def test_upcoming_and_calendar_hide_due_dates_past_end_date(seeded_db):
    # 이미 그런 상태로 남은 운영 행(다음 기한 > 종료일, 아직 활성)도 숨긴다.
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency="monthly",
        start_date=date(2026, 11, 25), end_date=date(2026, 11, 30), created_by=user.id,
    )
    recurring.next_due_date = date(2026, 12, 25)
    db.commit()

    assert recurring_service.upcoming(db, within_days=30, today=date(2026, 12, 1)) == []
    assert recurring_service.occurrences_in_range(db, date(2026, 12, 1), date(2026, 12, 31)) == []


def _monthly(seeded_db, start=date(2026, 8, 25), **kw):
    return recurring_service.create_recurring(
        seeded_db["db"],
        name="통신비",
        category_id=seeded_db["rent"].id,
        amount=Decimal("55000"),
        frequency="monthly",
        start_date=start,
        created_by=seeded_db["user"].id,
        **kw,
    )


def test_skip_next_advances_one_occurrence_without_a_transaction(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)

    skipped = recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))

    assert skipped.next_due_date == date(2026, 9, 25) and skipped.is_active
    assert recurring_service.generate_due_transactions(db, today=date(2026, 9, 1)) == []
    [tx] = recurring_service.generate_due_transactions(db, today=date(2026, 9, 25))
    assert tx.transaction_date == date(2026, 9, 25)


def test_skip_next_rejects_a_stale_due_date(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))

    # 같은 화면에서 한 번 더 누르면(이미 9월로 넘어감) 두 회차를 건너뛰지 않는다
    with pytest.raises(recurring_service.RecurringSkipConflictError):
        recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))
    assert db.get(type(recurring), recurring.id).next_due_date == date(2026, 9, 25)


def test_skip_next_rejects_inactive_and_returns_none_for_missing(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    recurring_service.deactivate_recurring(db, recurring.id)

    with pytest.raises(recurring_service.RecurringSkipConflictError):
        recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))
    assert recurring_service.skip_next(db, 999, date(2026, 8, 25)) is None


def test_skipping_the_last_occurrence_turns_it_off(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db, end_date=date(2026, 9, 10))

    skipped = recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))

    assert skipped.is_active is False


def test_unskip_brings_the_occurrence_back(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    assert recurring_service.skip_next(db, recurring.id, date(2026, 8, 25)).skipped_due_date == date(2026, 8, 25)

    restored = recurring_service.unskip(db, recurring.id, date(2026, 8, 25))

    assert restored.next_due_date == date(2026, 8, 25) and restored.skipped_due_date is None
    # 예정일이 지난 뒤 되살려도 그 날짜로 한 건만 생긴다
    [tx] = recurring_service.generate_due_transactions(db, today=date(2026, 8, 28))
    assert tx.transaction_date == date(2026, 8, 25)
    with pytest.raises(recurring_service.RecurringSkipConflictError):
        recurring_service.unskip(db, recurring.id, date(2026, 8, 25))


def test_unskip_turns_the_last_occurrence_back_on(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db, end_date=date(2026, 9, 10))
    recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))

    restored = recurring_service.unskip(db, recurring.id, date(2026, 8, 25))

    assert restored.is_active and restored.next_due_date == date(2026, 8, 25)


@pytest.mark.parametrize("change", ["generate", "deactivate", "reactivate"])
def test_unskip_is_refused_once_the_schedule_moved_on(seeded_db, change):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))

    if change == "generate":
        recurring_service.generate_due_transactions(db, today=date(2026, 9, 25))
    else:
        recurring_service.deactivate_recurring(db, recurring.id)
        if change == "reactivate":
            recurring_service.reactivate_recurring(db, recurring.id, today=date(2026, 8, 20))

    with pytest.raises(recurring_service.RecurringSkipConflictError):
        recurring_service.unskip(db, recurring.id, date(2026, 8, 25))
    assert recurring_service.unskip(db, 999, date(2026, 8, 25)) is None


def _record(db, recurring, user, due=date(2026, 8, 25), on=date(2026, 8, 22), amount="56000"):
    return recurring_service.record_early(
        db, recurring.id, due, user_id=user.id, amount=Decimal(amount), transaction_date=on, today=date(2026, 8, 22)
    )


def test_record_early_writes_the_actual_payment_and_passes_the_occurrence(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    recurring = _monthly(seeded_db, tags=["통신"], amount_varies=True)

    tx = _record(db, recurring, user)

    assert (tx.transaction_date, tx.amount, tx.description) == (date(2026, 8, 22), Decimal("56000"), "통신비")
    assert tx.recurring_expense_id == recurring.id and tx.source == "recurring"
    assert not tx.amount_estimated and [t.name for t in tx.tags] == ["통신"]
    assert recurring.next_due_date == date(2026, 9, 25)
    assert recurring_service.generate_due_transactions(db, today=date(2026, 8, 25)) == []
    # 잘못 적어 지웠으면 그 회차를 되살릴 수 있다
    transaction_service.delete_transaction(db, tx.id)
    assert recurring_service.unskip(db, recurring.id, date(2026, 8, 25)).next_due_date == date(2026, 8, 25)


def test_record_early_refuses_stale_occurrence_and_future_date(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    recurring = _monthly(seeded_db)
    with pytest.raises(recurring_service.RecurringRecordDateError):
        _record(db, recurring, user, on=date(2026, 8, 23))
    _record(db, recurring, user)
    with pytest.raises(recurring_service.RecurringSkipConflictError):
        _record(db, recurring, user)  # 두 번 눌러도 한 건만
    assert recurring.next_due_date == date(2026, 9, 25)
    assert db.query(Transaction).filter_by(recurring_expense_id=recurring.id).count() == 1


def test_record_early_last_occurrence_ends_it(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    recurring = _monthly(seeded_db, end_date=date(2026, 9, 10))
    _record(db, recurring, user)
    assert recurring.is_active is False


@pytest.mark.parametrize("handled", ["generated", "skipped", "recorded"])
def test_moving_the_day_later_does_not_repeat_this_month(seeded_db, handled):
    """8월 회차를 이미 적었거나 넘겼는데 날짜를 25일 → 28일로 바꾸면 8/28에 한 번 더 적히던 문제."""
    db, user = seeded_db["db"], seeded_db["user"]
    recurring = _monthly(seeded_db)
    today = date(2026, 8, 22)
    if handled == "generated":
        today = date(2026, 8, 25)
        recurring_service.generate_due_transactions(db, today=today)
    elif handled == "skipped":
        recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))
    else:
        _record(db, recurring, user)

    for day in (28, 30):  # 거듭 바꿔도
        recurring_service.update_recurring(db, recurring.id, today=today, start_date=date(2026, 8, day))
        assert recurring.next_due_date == date(2026, 9, day)


def test_moving_the_day_still_posts_a_month_not_handled_yet(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 25))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 9, 3), start_date=date(2026, 8, 28))
    assert recurring.next_due_date == date(2026, 9, 28)  # 9월은 아직 안 적었다
    # 여러 날 중 하루만 남기는 것은 그달의 남은 날이 맞다
    twice = _monthly(seeded_db, start=date(2026, 8, 5), days_of_month=[5, 25])
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 5))
    recurring_service.update_recurring(db, twice.id, today=date(2026, 8, 6), days_of_month=[25])
    assert twice.next_due_date == date(2026, 8, 25)


def test_unskip_is_refused_while_the_early_record_exists(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    recurring = _monthly(seeded_db)
    tx = _record(db, recurring, user)
    with pytest.raises(recurring_service.RecurringSkipConflictError, match="미리 적은 내역"):
        recurring_service.unskip(db, recurring.id, date(2026, 8, 25))
    assert recurring.next_due_date == date(2026, 9, 25)

    transaction_service.delete_transaction(db, tx.id)
    assert recurring_service.unskip(db, recurring.id, date(2026, 8, 25)).next_due_date == date(2026, 8, 25)


def test_reschedule_keeps_the_skipped_occurrence_restorable(seeded_db):
    db = seeded_db["db"]
    recurring = _monthly(seeded_db)
    recurring_service.skip_next(db, recurring.id, date(2026, 8, 25))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 8, 20), days_of_month=[28])
    recurring_service.unskip(db, recurring.id, date(2026, 8, 28))  # 새 날짜로 되살아난다
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 28))
    assert recurring.next_due_date == date(2026, 9, 28)

    # 시작일을 그 회차 뒤로 옮기면 되살릴 자리가 없다
    recurring_service.skip_next(db, recurring.id, date(2026, 9, 28))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 9, 1), start_date=date(2027, 1, 5), days_of_month=None)
    assert recurring.skipped_due_date is None and recurring.next_due_date == date(2027, 1, 5)


def _every(seeded_db, frequency, start):
    return recurring_service.create_recurring(
        seeded_db["db"], name="용돈", category_id=seeded_db["rent"].id, amount=Decimal("50000"),
        frequency=frequency, start_date=start, created_by=seeded_db["user"].id,
    )


@pytest.mark.parametrize(
    ("frequency", "start", "today", "moved", "expected"),
    [
        # 이번 주 월요일분을 적은 뒤 금요일로 — 같은 주 금요일에 또 적지 않는다
        ("weekly", date(2026, 8, 10), date(2026, 8, 11), date(2026, 8, 14), date(2026, 8, 21)),
        # 올해 3월분을 적은 뒤 10월로 — 올해 10월에 또 적지 않는다
        ("yearly", date(2026, 3, 10), date(2026, 8, 1), date(2026, 10, 10), date(2027, 10, 10)),
    ],
)
def test_moving_the_day_does_not_repeat_this_week_or_year(seeded_db, frequency, start, today, moved, expected):
    db = seeded_db["db"]
    recurring = _every(seeded_db, frequency, start)
    recurring_service.generate_due_transactions(db, today=start)

    recurring_service.update_recurring(db, recurring.id, today=today, start_date=moved)

    assert recurring.next_due_date == expected
    assert recurring_service.generate_due_transactions(db, today=moved) == []


def test_moving_the_weekday_still_posts_a_week_not_handled_yet(seeded_db):
    db = seeded_db["db"]
    recurring = _every(seeded_db, "weekly", date(2026, 8, 10))
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 10))
    # 다음 주(8/17~)는 아직 안 적었다 — 그 주 수요일에 적는다
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 8, 17), start_date=date(2026, 8, 12))
    assert recurring.next_due_date == date(2026, 8, 19)


def test_changing_the_frequency_looks_only_from_today(seeded_db):
    """매주 → 매달처럼 주기를 바꾸면 지난 주기와 견줄 수 없다 — 오늘 이후 첫 기한."""
    db = seeded_db["db"]
    recurring = _every(seeded_db, "weekly", date(2026, 8, 10))
    recurring_service.generate_due_transactions(db, today=date(2026, 8, 10))
    recurring_service.update_recurring(
        db, recurring.id, today=date(2026, 8, 11), frequency="monthly", start_date=date(2026, 8, 20)
    )
    assert recurring.next_due_date == date(2026, 8, 20)


def test_reschedule_keeps_a_skipped_week_restorable_on_the_new_weekday(seeded_db):
    db = seeded_db["db"]
    recurring = _every(seeded_db, "weekly", date(2026, 8, 10))
    recurring_service.skip_next(db, recurring.id, date(2026, 8, 10))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 8, 10), start_date=date(2026, 8, 14))
    assert (recurring.skipped_due_date, recurring.next_due_date) == (date(2026, 8, 14), date(2026, 8, 21))

    recurring_service.unskip(db, recurring.id, date(2026, 8, 14))  # 그 주 금요일로 되살아난다
    assert len(recurring_service.generate_due_transactions(db, today=date(2026, 8, 14))) == 1
    assert recurring.next_due_date == date(2026, 8, 21)


def test_reschedule_keeps_a_skipped_year_restorable_on_the_new_date(seeded_db):
    db = seeded_db["db"]
    recurring = _every(seeded_db, "yearly", date(2026, 3, 10))
    recurring_service.skip_next(db, recurring.id, date(2026, 3, 10))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 3, 1), start_date=date(2026, 10, 31))
    assert (recurring.skipped_due_date, recurring.next_due_date) == (date(2026, 10, 31), date(2027, 10, 31))


@pytest.mark.parametrize(
    ("frequency", "start", "days", "expected"),
    [
        ("monthly", date(2025, 1, 1), None, date(2026, 9, 1)),  # 8/1은 지났다
        ("monthly", date(2025, 1, 31), None, date(2026, 8, 31)),
        ("monthly", date(2025, 1, 5), [5, 25], date(2026, 8, 25)),
        ("weekly", date(2020, 1, 6), None, date(2026, 8, 10)),  # 월요일 — 오늘이 그 요일이면 오늘
        ("yearly", date(2021, 3, 10), None, date(2027, 3, 10)),
        ("monthly", date(2026, 9, 1), None, date(2026, 9, 1)),  # 시작일이 안 지났으면 그대로
    ],
)
def test_create_with_a_past_start_date_starts_from_today(seeded_db, frequency, start, days, expected):
    """시작일이 지난 채 등록하면 지난 회차는 적지 않고 오늘 이후 첫 회차부터(`first_due_from`)."""
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring = recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency=frequency, start_date=start,
        created_by=user.id, days_of_month=days, first_due_from=date(2026, 8, 10),
    )
    assert recurring.next_due_date == expected
    assert recurring_service.generate_due_transactions(db, today=date(2026, 8, 9)) == []


def test_create_without_first_due_from_backfills_past_occurrences(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"), frequency="monthly",
        start_date=date(2026, 5, 25), created_by=user.id,
    )
    assert len(recurring_service.generate_due_transactions(db, today=date(2026, 8, 10))) == 3  # 5·6·7월


def test_create_from_today_refuses_when_nothing_is_left_before_the_end_date(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    with pytest.raises(recurring_service.RecurringNothingLeftError):
        recurring_service.create_recurring(
            db, name="할부", category_id=rent.id, amount=Decimal("50000"), frequency="monthly",
            start_date=date(2026, 1, 5), end_date=date(2026, 7, 5), created_by=user.id,
            first_due_from=date(2026, 8, 10),
        )


def test_old_weekly_schedule_change_and_reactivation_land_after_today(seeded_db):
    """시작일이 4.6년보다 오래된 매주 반복도 한 번에 건너뛴다 — 앞당기는 횟수 상한에 걸려 과거에 남지 않게."""
    db = seeded_db["db"]
    recurring = _every(seeded_db, "weekly", date(2020, 1, 6))
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 8, 10), start_date=date(2020, 1, 8))
    assert recurring.next_due_date == date(2026, 8, 12)
    recurring_service.deactivate_recurring(db, recurring.id)
    recurring_service.reactivate_recurring(db, recurring.id, today=date(2026, 8, 13))
    assert recurring.next_due_date == date(2026, 8, 19)


@pytest.mark.parametrize("frequency", ["weekly", "monthly", "yearly"])
@pytest.mark.parametrize("days", [None, [5, 25], [31]])
def test_jump_near_lands_on_an_occurrence_just_before_the_floor(frequency, days):
    """한 번에 건너뛴 날이 한 회차씩 센 결과와 같은 일정 위에 있고, floor를 넘지 않는다."""
    if frequency != "monthly" and days:
        return
    start = date(2019, 1, 31) if days == [31] or days is None else date(2019, 1, 5)
    day_of_month = min(days) if days else start.day
    for floor in (date(2019, 2, 1), date(2024, 2, 29), date(2026, 8, 10), date(2026, 12, 31)):
        jumped = recurring_service._jump_near(start, floor, frequency, day_of_month, days)
        assert jumped <= floor or jumped == start
        walk, seen = start, {start}
        while walk < floor:
            walk = advance_recurring_date(walk, frequency, day_of_month, days)
            seen.add(walk)
        assert jumped in seen
