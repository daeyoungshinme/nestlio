"""CSV 가져오기가 예상 금액으로 자동 기록된 반복거래(관리비 등)의 실제 금액을 채운다."""

from datetime import date
from decimal import Decimal

from app.models.transaction import Transaction
from app.services import transaction_import_service, transaction_refund_service
from tests.factories import make_transaction

DAY = date(2026, 8, 5)


def _bill(db, user, category, amount="200000", day=DAY, **kw):
    return make_transaction(db, user, category, amount, day, description="관리비", amount_estimated=True, source="recurring", **kw)


def test_bank_row_a_few_days_later_sets_the_real_amount(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)

    result = transaction_import_service.import_csv(db, "2026-08-07,지출,주거,187400,아파트 관리비\n", user.id)

    assert (result["created"], result["confirmed"]) == (0, 1)
    db.refresh(bill)
    assert (bill.amount, bill.amount_estimated, bill.transaction_date) == (Decimal("187400"), False, date(2026, 8, 7))
    # 날짜도 실제로 나간 날로 옮겨 같은 파일을 다시 올려도 이미 있는 거래다
    again = transaction_import_service.import_csv(db, "2026-08-07,지출,주거,187400,아파트 관리비\n", user.id)
    assert (again["created"], again["confirmed"]) == (0, 0)


def test_matching_amount_on_the_same_day_just_clears_the_mark(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)

    result = transaction_import_service.import_csv(db, "2026-08-05,지출,주거,200000,관리비\n", user.id)

    assert (result["created"], result["confirmed"], result["skipped"]) == (0, 1, [])
    db.refresh(bill)
    assert bill.amount_estimated is False


def test_unrelated_or_far_rows_are_created_as_usual(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    csv_text = "2026-08-09,지출,주거,187400,관리비\n2026-08-06,지출,식비,9000,편의점\n2026-08-06,수입,급여,187400,관리비\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert (result["created"], result["confirmed"]) == (3, 0)
    db.refresh(bill)
    assert (bill.amount, bill.amount_estimated) == (Decimal("200000"), True)


def test_does_not_shrink_below_recorded_refunds(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    transaction_refund_service.create_refund(db, bill.id, user_id=user.id, amount=Decimal("190000"), transaction_date=DAY)

    result = transaction_import_service.import_csv(db, "2026-08-06,지출,주거,187400,관리비\n", user.id)

    assert (result["created"], result["confirmed"]) == (1, 0)
    assert db.get(Transaction, bill.id).amount == Decimal("200000")


def test_keeps_the_date_when_a_refund_came_earlier(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    bill = _bill(db, user, rent)
    transaction_refund_service.create_refund(
        db, bill.id, user_id=user.id, amount=Decimal("10000"), transaction_date=date(2026, 8, 6)
    )

    result = transaction_import_service.import_csv(db, "2026-08-07,지출,주거,187400,관리비\n", user.id)

    assert result["confirmed"] == 1
    db.refresh(bill)
    assert (bill.amount, bill.transaction_date) == (Decimal("187400"), DAY)
