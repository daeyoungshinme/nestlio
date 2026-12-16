from datetime import date
from decimal import Decimal
from functools import partial
from unittest.mock import patch

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.errors import InvalidInputError
from app.models.category import Category
from app.schemas.expense_project import ExpenseProjectItemIn
from app.services import (
    account_service,
    card_service,
    expense_project_service,
    transaction_import_inference,
    transaction_import_parsing,
    transaction_import_service,
    transaction_refund_service,
    transaction_service,
    transaction_trend_service,
)
from app.services.growlio_client import GrowlioNotConfiguredError
from tests.factories import make_transaction, make_user


def test_export_csv_round_trips_through_import(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("12000"), transaction_date=date(2026, 7, 5), description="점심")
    transaction_service.create_transaction(db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("3000000"), transaction_date=date(2026, 7, 1), description="월급")

    transactions = transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))
    csv_text = transaction_import_service.export_csv(transactions)

    assert "점심" in csv_text
    assert "지출" in csv_text and "수입" in csv_text

    # wipe and re-import to prove the exported format is importable
    for tx in transactions:
        transaction_service.delete_transaction(db, tx.id)
    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 2
    assert result["skipped"] == []
    reimported = transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))
    assert len(reimported) == 2


def test_import_csv_returns_created_ids_for_undo(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = (
        "날짜,구분,카테고리,금액,메모\n"
        "2026-07-05,지출,식비,10000,점심\n"
        "2026-07-06,지출,식비,5000,저녁\n"
    )

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 2
    assert len(result["created_ids"]) == 2
    created = {tx.id for tx in transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))}
    assert set(result["created_ids"]) == created


def test_import_csv_skips_unknown_category_and_reports_reason(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "날짜,구분,카테고리,금액,메모\n2026-07-05,지출,없는카테고리,10000,test\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 0
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["line"] == 1


def test_import_csv_skips_malformed_amount_but_keeps_valid_rows(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = (
        "날짜,구분,카테고리,금액,메모\n"
        "2026-07-05,지출,식비,not-a-number,broken\n"
        "2026-07-06,지출,식비,5000,ok\n"
    )

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["line"] == 1


def _expense(db, user, category, description, day=1):
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 6, day), description=description,
    )


def _category_of(db, description):
    txs = transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))
    return next(tx.category.name for tx in txs if tx.description == description)


def test_import_blank_category_uses_most_frequent_category_for_same_memo(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    _expense(db, user, food, "편의점", day=1)
    _expense(db, user, food, "편의점", day=2)
    _expense(db, user, rent, "편의점", day=3)

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,편의점\n", user.id)

    assert result["created"] == 1
    assert _category_of(db, "편의점") == "식비"
    assert result["auto_categorized"] == [{"line": 1, "description": "편의점", "category_name": "식비", "source": "history"}]


def test_import_tie_in_memo_history_prefers_most_recent(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    _expense(db, user, food, "관리비", day=1)
    _expense(db, user, rent, "관리비", day=20)

    transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,관리비\n", user.id)

    assert _category_of(db, "관리비") == "주거비"


def test_import_explicit_category_is_not_overridden_by_memo(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _expense(db, user, food, "꽃다발")

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,경조사비,5000,꽃다발\n", user.id)

    assert _category_of(db, "꽃다발") == "경조사비"
    assert result["auto_categorized"] == []


def test_import_unknown_category_name_falls_back_to_memo(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _expense(db, user, food, "점심")

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,외식,5000,점심\n", user.id)

    assert result["created"] == 1
    assert _category_of(db, "점심") == "식비"


def test_import_memo_history_of_other_type_is_ignored(seeded_db):
    db, user, salary = seeded_db["db"], seeded_db["user"], seeded_db["salary"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("100"),
        transaction_date=date(2026, 6, 1), description="이자",
    )

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,이자\n", user.id)

    assert result["created"] == 0
    assert "메모로도 추론하지 못했습니다" in result["skipped"][0]["reason"]


def test_import_partial_memo_match_uses_longest_known_memo(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    _expense(db, user, food, "스타벅스")
    _expense(db, user, rent, "스타")

    transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,스타벅스 강남점\n", user.id)

    assert _category_of(db, "스타벅스 강남점") == "식비"


def test_import_partial_memo_same_length_prefers_more_history(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    _expense(db, user, rent, "강남")
    _expense(db, user, food, "커피")
    _expense(db, user, food, "커피")

    transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,강남 커피\n", user.id)

    assert _category_of(db, "강남 커피") == "식비"


def test_import_partial_memo_skips_longer_memo_without_eligible_category(seeded_db):
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=salary.id, type_="income", amount=Decimal("100"),
        transaction_date=date(2026, 6, 1), description="스타벅스",
    )
    _expense(db, user, food, "스타")
    cafe = Category(name="카페", kind="expense", type="variable", color="#000000")
    db.add(cafe)
    db.commit()
    _expense(db, user, cafe, "스타벅스")
    cafe.is_active = False
    db.commit()

    transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,스타벅스 강남점\n", user.id)

    assert _category_of(db, "스타벅스 강남점") == "식비"


def test_import_memo_match_ignores_case_and_spacing(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    _expense(db, user, food, "GS25  역삼")

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,gs25 역삼\n", user.id)

    assert result["created"] == 1
    assert _category_of(db, "gs25 역삼") == "식비"


def test_import_learns_from_earlier_rows_in_same_file(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "2026-07-05,지출,주거비,5000,세탁소\n2026-07-06,지출,,5000,세탁소\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 2
    assert [r["line"] for r in result["auto_categorized"]] == [2]


def test_import_blank_category_without_memo_history_is_skipped(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,처음보는가게\n", user.id)

    assert result["created"] == 0
    assert result["skipped"][0]["reason"] == "카테고리가 비어 있고 메모로도 추론하지 못했습니다"


@pytest.mark.parametrize(
    "raw",
    ["2026-07-05", "2026.07.05", "2026.7.5", "2026/07/05", "2026. 07. 05.", "20260705", "2026.07.05 13:24", " 2026.07.05 "],
)
def test_parse_date_accepts_bank_export_formats(raw):
    assert transaction_import_parsing.parse_date(raw) == date(2026, 7, 5)


@pytest.mark.parametrize("raw", ["07.05.2026", "2026.13.01", "어제", ""])
def test_parse_date_rejects_unreadable_dates(raw):
    with pytest.raises(ValueError):
        transaction_import_parsing.parse_date(raw)


@pytest.mark.parametrize("raw", ["12000", "12,000", "12,000원", " ₩12,000 ", "12000.50"])
def test_parse_amount_strips_separators(raw):
    assert transaction_import_parsing.parse_amount(raw) in (Decimal("12000"), Decimal("12000.50"))


def test_import_accepts_dotted_dates_and_comma_amounts(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, '2026.07.05,지출,식비,"12,000",점심\n', user.id)

    assert result["skipped"] == []
    assert [(tx.transaction_date, tx.amount) for tx in _july(db)] == [(date(2026, 7, 5), Decimal("12000"))]


def test_import_uses_merchant_keyword_when_no_history(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,스타벅스 역삼점\n", user.id)

    assert result["created"] == 1
    assert result["auto_categorized"][0]["category_name"] == "식비"
    assert result["auto_categorized"][0]["source"] == "keyword"


def test_import_history_beats_merchant_keyword(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    _expense(db, user, rent, "스타벅스 역삼점")

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,스타벅스 역삼점\n", user.id)

    assert result["auto_categorized"][0]["category_name"] == "주거비"
    assert result["auto_categorized"][0]["source"] == "history"


def test_keyword_category_prefers_longest_keyword_and_skips_missing_category(seeded_db):
    db = seeded_db["db"]
    by_name = {c.name: c for c in db.query(Category).all()}

    # "쿠팡이츠"(식비)가 "쿠팡"(장보기 — seeded_db엔 없음)보다 길다
    assert transaction_import_inference.keyword_category("쿠팡이츠 주문", by_name).name == "식비"
    # 장보기 카테고리가 없는 가구라 키워드는 무시된다
    assert transaction_import_inference.keyword_category("이마트 성수점", by_name) is None


def test_import_unmatched_rows_go_to_fallback_category(seeded_db):
    db, user, events = seeded_db["db"], seeded_db["user"], seeded_db["events"]
    csv_text = "2026-07-05,지출,,5000,처음보는가게\n2026-07-06,수입,,5000,처음보는입금\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id, fallback_category_id=events.id)

    assert result["created"] == 1
    assert result["auto_categorized"] == [
        {"line": 1, "description": "처음보는가게", "category_name": "경조사비", "source": "fallback"}
    ]
    # 지출 기본 카테고리는 수입 행에 쓰지 않는다
    assert [s["line"] for s in result["skipped"]] == [2]


def test_import_unknown_fallback_category_is_rejected(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    with pytest.raises(InvalidInputError):
        transaction_import_service.import_csv(db, "2026-07-05,지출,,5000,x\n", user.id, fallback_category_id=99999)


def test_export_includes_account_and_payment_method_and_round_trips(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    card = account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"),
        transaction_date=date(2026, 7, 5), description="점심", account_id=card.id, payment_method="credit_card",
    )
    txs = _july(db)
    csv_text = transaction_import_service.export_csv(txs)
    assert csv_text.splitlines()[0] == "날짜,구분,카테고리,금액,메모,입력자,계좌,결제수단,소유자,카드,지출묶음,묶음항목,태그"
    assert csv_text.splitlines()[1].endswith(",신한통장,신용카드,공통,,,,")

    transaction_service.delete_transaction(db, txs[0].id)
    transaction_import_service.import_csv(db, csv_text, user.id)

    [tx] = _july(db)
    assert (tx.account_id, tx.payment_method) == (card.id, "credit_card")


def test_import_reads_columns_by_header_name_in_any_order(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    account = account_service.create_account(db, "국민은행 생활비", "bank", Decimal("0"))
    csv_text = "결제수단,메모,금액,계좌,구분,날짜\n계좌이체,관리비,120000,국민은행,지출,2026.07.05\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id, fallback_category_id=seeded_db["rent"].id)

    assert result["created"] == 1
    [tx] = _july(db)
    assert (tx.amount, tx.account_id, tx.payment_method) == (Decimal("120000"), account.id, "transfer")


def test_import_header_missing_required_column_is_rejected(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    with pytest.raises(InvalidInputError, match="금액"):
        transaction_import_service.import_csv(db, "날짜,구분,메모\n2026-07-05,지출,점심\n", user.id)


def test_import_unknown_account_is_reported_and_row_still_imported(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "날짜,구분,카테고리,금액,메모,계좌\n2026-07-05,지출,식비,5000,점심,없는통장\n2026-07-06,지출,식비,5000,저녁,없는통장\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 2
    assert result["unmatched_accounts"] == ["없는통장"]
    assert all(tx.account_id is None for tx in _july(db))


def test_import_merges_rows_from_different_accounts_using_first_filled_values(seeded_db):
    # 계좌·결제수단은 병합 기준이 아니다 — 처음 합쳐 가져온 줄에 나중에 다른 계좌를 채워 다시 올려도 같은 묶음이 돼야
    # 기존 거래를 찾는다. 값은 처음 나온 비어 있지 않은 것.
    db, user = seeded_db["db"], seeded_db["user"]
    account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    hyundai = account_service.create_account(db, "국민통장", "bank", Decimal("0"))
    csv_text = (
        "날짜,구분,카테고리,금액,메모,계좌,결제수단\n"
        "2026-07-05,지출,식비,5000,점심,,\n"
        "2026-07-05,지출,식비,5000,점심,국민통장,체크카드\n"
        "2026-07-05,지출,식비,5000,점심,신한통장,신용카드\n"
    )

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 1
    [tx] = _july(db)
    assert (tx.amount, tx.account_id, tx.payment_method) == (Decimal("15000"), hyundai.id, "debit_card")


_spouse = partial(make_user)


def test_reupload_with_filled_columns_backfills_existing_transaction(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    card = account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    spouse = _spouse(db)
    transaction_import_service.import_csv(db, "2026-07-05,지출,식비,5000,점심\n", user.id)
    csv_text = transaction_import_service.export_csv(_july(db))
    filled = csv_text.replace(",,,공통", ",신한통장,신용카드,Spouse 2")
    assert filled != csv_text

    result = transaction_import_service.import_csv(db, filled, user.id)

    assert (result["created"], result["updated"], result["skipped"]) == (0, 1, [])
    [tx] = _july(db)
    assert (tx.account_id, tx.payment_method, tx.owner_user_id, tx.category_id) == (
        card.id, "credit_card", spouse.id, food.id,
    )


def test_backfill_never_overwrites_existing_values(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    mine = account_service.create_account(db, "내통장", "bank", Decimal("0"))
    account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"),
        transaction_date=date(2026, 7, 5), description="점심", account_id=mine.id, payment_method="cash",
    )

    result = transaction_import_service.import_csv(
        db, "날짜,구분,카테고리,금액,메모,계좌,결제수단,소유자\n2026-07-05,지출,식비,5000,점심,신한통장,신용카드,Spouse 1\n", user.id
    )

    assert result["updated"] == 1  # 비어 있던 소유자만
    [tx] = _july(db)
    assert (tx.account_id, tx.payment_method, tx.owner_user_id) == (mine.id, "cash", user.id)


def test_reupload_without_new_values_is_skipped_as_duplicate(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "날짜,구분,카테고리,금액,메모,소유자\n2026-07-05,지출,식비,5000,점심,공통\n"
    transaction_import_service.import_csv(db, csv_text, user.id)

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert (result["created"], result["updated"]) == (0, 0)
    assert result["skipped"][0]["reason"] == transaction_import_service.DUPLICATE_REASON


def test_reupload_of_merged_rows_with_different_accounts_backfills_instead_of_duplicating(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    shinhan = account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    account_service.create_account(db, "국민통장", "bank", Decimal("0"))
    transaction_import_service.import_csv(db, "2026-07-05,지출,식비,8000,점심\n2026-07-05,지출,식비,4000,점심\n", user.id)

    result = transaction_import_service.import_csv(
        db,
        "날짜,구분,카테고리,금액,메모,계좌\n2026-07-05,지출,식비,8000,점심,신한통장\n2026-07-05,지출,식비,4000,점심,국민통장\n",
        user.id,
    )

    assert (result["created"], result["updated"]) == (0, 1)
    [tx] = _july(db)
    assert (tx.amount, tx.account_id) == (Decimal("12000"), shinhan.id)


def test_reupload_backfills_line_by_line_when_existing_rows_were_not_merged(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    card = account_service.create_account(db, "신한통장", "bank", Decimal("0"))
    for amount in ("8000", "4000"):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal(amount),
            transaction_date=date(2026, 7, 5), description="점심",
        )

    result = transaction_import_service.import_csv(
        db,
        "날짜,구분,카테고리,금액,메모,계좌\n2026-07-05,지출,식비,8000,점심,신한통장\n2026-07-05,지출,식비,4000,점심,신한통장\n",
        user.id,
    )

    assert (result["created"], result["updated"]) == (0, 2)
    assert all(tx.account_id == card.id for tx in _july(db))


@pytest.mark.parametrize(
    ("raw_owner", "expected"),
    [("Spouse 1", "user"), ("spouse1@example.com", "user"), ("공통", None), ("공동", None), ("", None)],
)
def test_import_owner_column(seeded_db, raw_owner, expected):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(
        db, f"날짜,구분,카테고리,금액,메모,소유자\n2026-07-05,지출,식비,5000,점심,{raw_owner}\n", user.id
    )

    assert result["unmatched_owners"] == []
    [tx] = _july(db)
    assert tx.owner_user_id == (user.id if expected else None)


def test_import_unknown_owner_is_reported(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(
        db, "날짜,구분,카테고리,금액,메모,소유자\n2026-07-05,지출,식비,5000,점심,모르는사람\n", user.id
    )

    assert result["created"] == 1
    assert result["unmatched_owners"] == ["모르는사람"]


def test_import_headerless_nine_column_row_reads_owner_by_position(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    transaction_import_service.import_csv(db, "2026-07-05,지출,식비,5000,점심,누군가,,,Spouse 1\n", user.id)

    [tx] = _july(db)
    assert tx.owner_user_id == user.id


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        ("신용카드", "credit_card"),
        ("삼성카드", "credit_card"),
        ("체크카드", "debit_card"),
        ("현금", "cash"),
        ("계좌이체", "transfer"),
        ("송금", "transfer"),
        ("debit_card", "debit_card"),
        ("페이", "other"),
    ],
)
def test_parse_payment_method(raw, expected):
    assert transaction_import_parsing.parse_payment_method(raw) == expected


def test_match_account_prefers_exact_then_longest_partial(seeded_db):
    db = seeded_db["db"]
    shinhan = account_service.create_account(db, "신한", "bank", Decimal("0"))
    shinhan_main = account_service.create_account(db, "신한통장(본인)", "bank", Decimal("0"))
    accounts = transaction_import_parsing.NameIndex([shinhan, shinhan_main])

    assert accounts.match("신한") is shinhan
    assert accounts.match("신한통장") is shinhan_main
    assert accounts.match("하나") is None


def _july(db):
    return transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))


def test_import_merges_same_day_similar_memo_rows(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = (
        "2026-07-05,지출,식비,8000,스타벅스\n"
        "2026-07-05,지출,식비,4000,스타벅스 강남점\n"
        "2026-07-05,지출,식비,3000, 스타벅스 \n"
    )

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 1
    assert [(tx.description, tx.amount) for tx in _july(db)] == [("스타벅스", Decimal("15000"))]
    assert result["merged"] == [{"lines": [1, 2, 3], "description": "스타벅스", "amount": Decimal("15000")}]


@pytest.mark.parametrize(
    "second_row",
    [
        "2026-07-06,지출,식비,4000,점심",  # 다른 날
        "2026-07-05,수입,급여,4000,점심",  # 다른 구분
        "2026-07-05,지출,주거비,4000,점심",  # 다른 카테고리
        "2026-07-05,지출,식비,4000,저녁",  # 다른 메모
    ],
)
def test_import_does_not_merge_rows_that_differ(seeded_db, second_row):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, f"2026-07-05,지출,식비,8000,점심\n{second_row}\n", user.id)

    assert result["created"] == 2
    assert result["merged"] == []


def test_import_does_not_merge_blank_memos(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,식비,8000,\n2026-07-05,지출,식비,4000,\n", user.id)

    assert result["created"] == 2


def test_import_merges_inferred_category_with_explicit_one(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "2026-07-05,지출,식비,8000,점심\n2026-07-05,지출,,4000,점심\n"

    result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 1
    assert _july(db)[0].amount == Decimal("12000")
    assert [r["line"] for r in result["auto_categorized"]] == [2]


def test_import_skips_row_already_saved_with_similar_memo(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("8000"),
        transaction_date=date(2026, 7, 5), description="스타벅스",
    )

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,식비,8000,스타벅스 강남점\n", user.id)

    assert result["created"] == 0
    assert result["skipped"][0]["reason"] == transaction_import_service.DUPLICATE_REASON
    assert len(_july(db)) == 1


def test_import_same_memo_with_different_amount_is_not_duplicate(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("8000"),
        transaction_date=date(2026, 7, 5), description="점심",
    )

    result = transaction_import_service.import_csv(db, "2026-07-05,지출,식비,9000,점심\n", user.id)

    assert result["created"] == 1


def test_reimporting_same_csv_creates_nothing_twice(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "2026-07-05,지출,식비,8000,점심\n2026-07-05,지출,식비,4000,점심\n2026-07-06,지출,식비,5000,저녁\n"

    first = transaction_import_service.import_csv(db, csv_text, user.id)
    second = transaction_import_service.import_csv(db, csv_text, user.id)

    assert first["created"] == 2
    assert second["created"] == 0
    assert [s["line"] for s in second["skipped"]] == [1, 2, 3]
    assert len(_july(db)) == 2


def test_import_row_db_error_is_isolated_and_does_not_abort_whole_import(seeded_db):
    """한 행의 db.flush()가 DB 오류(정밀도 초과 등)를 내도 SAVEPOINT 롤백으로 그 행만 skip하고
    나머지 행과 최종 commit은 정상 진행된다 — 예전에는 세션이 오염돼 import 전체가 실패했다."""
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = (
        "날짜,구분,카테고리,금액,메모\n"
        "2026-07-05,지출,식비,10000,boom\n"
        "2026-07-06,지출,식비,5000,ok\n"
    )
    real_flush = db.flush

    def flaky_flush(*args, **kwargs):
        # "boom" 행을 flush할 때만 DB 오류를 시뮬레이션한다 (정밀도 초과 등을 흉내).
        if any(getattr(obj, "description", None) == "boom" for obj in db.new):
            raise SQLAlchemyError("simulated data error")
        return real_flush(*args, **kwargs)

    with patch.object(db, "flush", side_effect=flaky_flush):
        result = transaction_import_service.import_csv(db, csv_text, user.id)

    assert result["created"] == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["reason"] == transaction_import_service.SAVE_FAILED_REASON
    reimported = transaction_service.list_transactions(db, date(2026, 7, 1), date(2026, 7, 31))
    assert [tx.description for tx in reimported] == ["ok"]


def test_account_balance_reflects_initial_balance_plus_transactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "현금", "cash", Decimal("100000"))

    transaction_service.create_transaction(
        db, user_id=user.id, category_id=seeded_db["salary"].id, type_="income", amount=Decimal("50000"), transaction_date=date(2026, 7, 1), account_id=account.id
    )
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("20000"), transaction_date=date(2026, 7, 2), account_id=account.id
    )
    # a transaction on a *different* account (or no account) must not affect this balance
    transaction_service.create_transaction(db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("999999"), transaction_date=date(2026, 7, 3))

    balance = account_service.balances_for(db, [account.id])[account.id]

    assert balance == Decimal("130000")  # 100000 + 50000 - 20000


def test_deactivated_account_excluded_from_active_listing(seeded_db):
    db = seeded_db["db"]
    account = account_service.create_account(db, "비상금통장", "bank", Decimal("0"))

    account_service.deactivate_account(db, account.id)

    assert account.id not in [a.id for a in account_service.list_accounts(db, active_only=True)]
    assert account.id in [a.id for a in account_service.list_accounts(db, active_only=False)]


def test_yearly_monthly_breakdown_covers_all_twelve_months_in_order(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 3, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 11, 1))

    monthly = transaction_trend_service.yearly_monthly_breakdown(db, 2026)

    assert len(monthly) == 12
    assert [row["year_month"] for row in monthly] == [f"2026-{m:02d}" for m in range(1, 13)]
    assert monthly[2]["expense"] == Decimal("800000")  # March
    assert monthly[10]["expense"] == Decimal("800000")  # November
    assert monthly[0]["expense"] == Decimal("0")  # January untouched


def test_list_growlio_bank_accounts_filters_to_bank_type_only(seeded_db):
    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1500000.0},
            {"id": "growlio-acc-2", "name": "키움 증권", "asset_type": "STOCK_KIWOOM", "current_value_krw": 5000000.0},
        ],
    ):
        accounts = account_service.list_growlio_bank_accounts("token")

    assert [a["id"] for a in accounts] == ["growlio-acc-1"]


def test_import_from_growlio_creates_one_account_per_bank_account(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[
            {"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1500000.0},
            {"id": "growlio-acc-2", "name": "키움 증권", "asset_type": "STOCK_KIWOOM", "current_value_krw": 5000000.0},
        ],
    ):
        created = account_service.import_from_growlio(db, ["growlio-acc-1", "growlio-acc-2"], "token", user.id)

    assert len(created) == 1
    assert created[0].growlio_account_id == "growlio-acc-1"
    assert created[0].account_type == "bank"
    assert created[0].initial_balance == Decimal("1500000.0")
    # 가져오기를 실행한 사람 = 그 growlio 계정의 실제 소유자
    assert created[0].owner_user_id == user.id


def test_import_from_growlio_skips_already_linked_accounts(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    account_service.create_account(db, "기존계좌", "bank", Decimal("0"))
    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1.0}],
    ):
        first = account_service.import_from_growlio(db, ["growlio-acc-1"], "token", user.id)
        second = account_service.import_from_growlio(db, ["growlio-acc-1"], "token", user.id)

    assert len(first) == 1
    assert len(second) == 0


def test_import_from_growlio_propagates_not_configured_error(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        side_effect=GrowlioNotConfiguredError("not configured"),
    ):
        with pytest.raises(GrowlioNotConfiguredError):
            account_service.import_from_growlio(db, ["growlio-acc-1"], "token", user.id)


def test_deactivate_account_clears_growlio_link(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "growlio-acc-1", "name": "국민은행 입출금", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1.0}],
    ):
        created = account_service.import_from_growlio(db, ["growlio-acc-1"], "token", user.id)
    account = created[0]

    account_service.deactivate_account(db, account.id)
    db.refresh(account)

    assert account.is_active is False
    assert account.growlio_account_id is None


def test_yearly_totals_excludes_other_years(seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("800000"), transaction_date=date(2026, 6, 1))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("500000"), transaction_date=date(2025, 12, 31))
    transaction_service.create_transaction(db, user_id=user.id, category_id=rent.id, type_="expense", amount=Decimal("500000"), transaction_date=date(2027, 1, 1))

    totals = transaction_trend_service.yearly_totals(db, 2026)

    assert totals["expense"] == Decimal("800000")


def test_decode_upload_accepts_utf8_bom_and_cp949():
    assert transaction_import_service.decode_upload("날짜,구분".encode("utf-8-sig")) == "날짜,구분"
    assert transaction_import_service.decode_upload("날짜,구분".encode("cp949")) == "날짜,구분"


def test_decode_upload_rejects_unreadable_encoding_and_oversized(monkeypatch):
    from app.errors import InvalidInputError, PayloadTooLargeError

    with pytest.raises(InvalidInputError):
        transaction_import_service.decode_upload(b"\xff\xfe\xfa\xfb")
    monkeypatch.setattr(transaction_import_service.settings, "max_upload_size_mb", 1)
    with pytest.raises(PayloadTooLargeError):
        transaction_import_service.decode_upload(b"a" * (1024 * 1024 + 1))


def test_export_and_reimport_keep_card(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    bank = account_service.create_account(db, "월급통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "신한카드", "credit", bank.id)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"),
        transaction_date=date(2026, 7, 5), description="점심", card_id=card.id,
    )
    txs = _july(db)
    csv_text = transaction_import_service.export_csv(txs)
    assert csv_text.splitlines()[1].endswith(",월급통장,신용카드,공통,신한카드,,,")

    transaction_service.delete_transaction(db, txs[0].id)
    transaction_import_service.import_csv(db, csv_text, user.id)

    [tx] = _july(db)
    assert (tx.card_id, tx.account_id, tx.payment_method) == (card.id, bank.id, "credit_card")


@pytest.mark.parametrize(
    ("header", "row"),
    [
        ("날짜,구분,카테고리,금액,메모,카드", "2026-07-05,지출,식비,5000,점심,신한카드(본인)"),
        # 카드가 계좌 종류이던 시절의 내보내기 — 카드 이름이 계좌 칸에 있다
        ("날짜,구분,카테고리,금액,메모,계좌,결제수단", "2026-07-05,지출,식비,5000,점심,신한카드(본인),신용카드"),
        # 은행·카드 앱 CSV — 결제수단 칸에 카드 이름
        ("날짜,구분,카테고리,금액,메모,결제수단", "2026-07-05,지출,식비,5000,점심,신한카드"),
    ],
)
def test_import_finds_card_from_card_account_or_payment_column(seeded_db, header, row):
    db, user = seeded_db["db"], seeded_db["user"]
    bank = account_service.create_account(db, "월급통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "신한카드(본인)", "debit", bank.id)

    result = transaction_import_service.import_csv(db, f"{header}\n{row}\n", user.id)

    [tx] = _july(db)
    assert (tx.card_id, tx.account_id, tx.payment_method) == (card.id, bank.id, "debit_card")
    assert result["unmatched_accounts"] == [] and result["unmatched_cards"] == []


def test_import_generic_payment_label_is_not_matched_to_card(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    card_service.create_card(db, "카드", "debit", None)

    transaction_import_service.import_csv(db, "날짜,구분,카테고리,금액,메모,결제수단\n2026-07-05,지출,식비,5000,점심,신용카드\n", user.id)

    [tx] = _july(db)
    assert (tx.card_id, tx.payment_method) == (None, "credit_card")


def test_import_unknown_card_is_reported(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]

    result = transaction_import_service.import_csv(db, "날짜,구분,카테고리,금액,메모,카드\n2026-07-05,지출,식비,5000,점심,없는카드\n", user.id)

    [tx] = _july(db)
    assert tx.card_id is None
    assert result["unmatched_cards"] == ["없는카드"]


def test_reupload_with_card_backfills_existing_transaction(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    bank = account_service.create_account(db, "월급통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "신한카드", "credit", bank.id)
    transaction_import_service.import_csv(db, "날짜,구분,카테고리,금액,메모\n2026-07-05,지출,식비,5000,점심\n", user.id)

    result = transaction_import_service.import_csv(
        db, "날짜,구분,카테고리,금액,메모,카드\n2026-07-05,지출,식비,5000,점심,신한카드\n", user.id
    )

    [tx] = _july(db)
    assert result["updated"] == 1
    assert (tx.card_id, tx.account_id, tx.payment_method) == (card.id, bank.id, "credit_card")


def test_reimport_after_card_account_change_keeps_original_account(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old_bank = account_service.create_account(db, "예전통장", "bank", Decimal("0"))
    new_bank = account_service.create_account(db, "새통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "신한카드", "credit", old_bank.id)
    transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("5000"),
        transaction_date=date(2026, 7, 5), description="점심", card_id=card.id,
    )
    card_service.update_card(db, card.id, "신한카드", "credit", new_bank.id)
    txs = _july(db)
    csv_text = transaction_import_service.export_csv(txs)

    transaction_service.delete_transaction(db, txs[0].id)
    transaction_import_service.import_csv(db, csv_text, user.id)

    [tx] = _july(db)
    assert (tx.card_id, tx.account_id, tx.payment_method) == (card.id, old_bank.id, "credit_card")


def test_import_card_without_account_column_uses_card_payment_account(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    bank = account_service.create_account(db, "월급통장", "bank", Decimal("0"))
    card = card_service.create_card(db, "신한카드", "debit", bank.id)

    transaction_import_service.import_csv(
        db, "날짜,구분,카테고리,금액,메모,계좌,카드\n2026-07-05,지출,식비,5000,점심,,신한카드\n", user.id
    )

    [tx] = _july(db)
    assert (tx.card_id, tx.account_id) == (card.id, bank.id)


PROJECT_HEADER = "날짜,구분,카테고리,금액,메모,지출묶음,묶음항목"


def _project(db, name="결혼 준비", items=("예식장", "기타")):
    out = expense_project_service.create_project(db, name, [ExpenseProjectItemIn(name=i) for i in items])
    return {i["name"]: i["id"] for i in out["items"]}


def _import(seeded_db, *rows, header=PROJECT_HEADER, **kwargs):
    csv_text = "\n".join([header, *rows]) + "\n"
    return transaction_import_service.import_csv(seeded_db["db"], csv_text, seeded_db["user"].id, **kwargs)


def test_export_and_reimport_keep_project_item(seeded_db):
    db = seeded_db["db"]
    hall = _project(db)["예식장"]
    tx = make_transaction(db, seeded_db["user"], seeded_db["food"], "5000", date(2026, 7, 5), expense_project_item_id=hall)
    csv_text = transaction_import_service.export_csv(_july(db))
    assert csv_text.splitlines()[1].endswith(",결혼 준비,예식장,")

    transaction_service.delete_transaction(db, tx.id)
    # 헤더 없는 파일도 같은 칸 순서로 읽는다
    transaction_import_service.import_csv(db, csv_text.split("\n", 1)[1], seeded_db["user"].id)
    assert [t.expense_project_item_id for t in _july(db)] == [hall]


@pytest.mark.parametrize(
    ("cells", "expected"),
    [
        ("결혼 준비,예식장", "예식장"),
        (" 결혼  준비 , 예식장", "예식장"),
        (",예식장", "예식장"),
        (",기타", None),  # 두 묶음에 같은 이름이 있어 고를 수 없다
        ("결혼 준비,기타", "기타"),
        ("결혼 준비,예식", None),  # 부분 일치는 받지 않는다
        ("결혼 준비,", None),
        ("지난 묶음,폐백", None),  # 보관한 묶음
    ],
)
def test_import_matches_project_item_by_exact_name(seeded_db, cells, expected):
    db = seeded_db["db"]
    items = _project(db)
    _project(db, "이사", ("기타",))
    _project(db, "지난 묶음", ("폐백",))
    archived = next(p for p in expense_project_service.list_projects(db) if p["name"] == "지난 묶음")
    expense_project_service.set_active(db, archived["id"], False)

    result = _import(seeded_db, f"2026-07-05,지출,식비,5000,점심,{cells}")

    [tx] = _july(db)
    assert tx.expense_project_item_id == (items[expected] if expected else None)
    assert len(result["unmatched_project_items"]) == (0 if expected else 1)


def test_import_default_project_item_yields_to_written_one_and_skips_savings_and_income(seeded_db):
    db = seeded_db["db"]
    items = _project(db)
    db.add(Category(name="적금", type="fixed", color="#000000", is_savings=True))
    db.commit()

    result = _import(
        seeded_db,
        "2026-07-01,지출,식비,1000,가,,",
        "2026-07-02,지출,식비,2000,나,결혼 준비,없는항목",
        # 합쳐지는 두 줄 — 앞 줄이 비어 있어도 적힌 항목이 기본 항목보다 우선
        "2026-07-03,지출,식비,3000,다라,,",
        "2026-07-03,지출,식비,4000,다라,결혼 준비,예식장",
        "2026-07-04,지출,적금,5000,마,결혼 준비,예식장",
        f"2026-07-05,수입,{seeded_db['salary'].name},6000,바,결혼 준비,예식장",
        project_item_id=items["기타"],
    )

    by_day = {t.transaction_date.day: t.expense_project_item_id for t in _july(db)}
    assert by_day == {1: items["기타"], 2: items["기타"], 3: items["예식장"], 4: None, 5: None}
    assert result["unmatched_project_items"] == ["결혼 준비 › 없는항목"]


def test_reupload_fills_only_empty_project_item_and_is_idempotent(seeded_db):
    db = seeded_db["db"]
    items = _project(db)
    db.add(Category(name="적금", type="fixed", color="#000000", is_savings=True))
    db.commit()
    plain = "날짜,구분,카테고리,금액,메모"
    _import(seeded_db, "2026-07-01,지출,식비,1000,계약금", "2026-07-02,지출,적금,2000,웨딩적금", header=plain)
    rows = ["2026-07-01,지출,식비,1000,계약금", "2026-07-02,지출,식비,2000,웨딩적금"]

    first = _import(seeded_db, *rows, header=plain, project_item_id=items["예식장"])
    # 이미 묶인 거래는 다른 항목을 골라 다시 올려도 옮기지 않고, 겹친 기존 거래가 저축이면 묶지 않는다
    second = _import(seeded_db, *rows, header=plain, project_item_id=items["기타"])

    assert (first["created"], first["updated"]) == (0, 1)
    assert (second["created"], second["updated"], len(second["skipped"])) == (0, 0, 2)
    assert {t.transaction_date.day: t.expense_project_item_id for t in _july(db)} == {1: items["예식장"], 2: None}


def test_import_rejects_missing_or_archived_default_project_item(seeded_db):
    db = seeded_db["db"]
    hall = _project(db)["예식장"]
    expense_project_service.set_active(db, expense_project_service.list_projects(db)[0]["id"], False)
    for item_id in (hall, 9999):
        with pytest.raises(InvalidInputError):
            _import(seeded_db, "2026-07-01,지출,식비,1000,가,,", project_item_id=item_id)
    assert _july(db) == []


# --- 태그 칸 ---

TAG_HEADER = "날짜,구분,카테고리,금액,메모,태그"


def _names(tx):
    return [t.name for t in tx.tags]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("여행, 가족", ["가족", "여행"]),
        ("#여행 #가족", ["가족", "여행"]),
        ("여행，가족", ["가족", "여행"]),  # 전각 쉼표
        ("여행, 여행 , TRIP, trip", ["TRIP", "여행"]),  # 대소문자 무시 중복
        (" ,# ,", []),
        ("C#, 1#2", ["1#2", "C#"]),  # 이름 안의 #는 나누지 않는다
        ("##병원,#C#", ["C#", "병원"]),
    ],
)
def test_parse_tags_splits_and_dedupes(raw, expected):
    assert sorted(transaction_import_parsing.parse_tags(raw)) == expected


def test_parse_tags_caps_count_and_length():
    names = transaction_import_parsing.parse_tags(",".join(f"t{i}" for i in range(15)) + "," + "가" * 40)
    assert len(names) == transaction_import_parsing.MAX_IMPORT_TAGS
    assert transaction_import_parsing.parse_tags("가" * 40) == ["가" * 30]


def test_export_and_reimport_keep_tags(seeded_db):
    db = seeded_db["db"]
    tx = make_transaction(db, seeded_db["user"], seeded_db["food"], "5000", date(2026, 7, 5), tags=["여행", "C#", "가족"])
    csv_text = transaction_import_service.export_csv(_july(db))
    assert csv_text.splitlines()[1].endswith(',"C#, 가족, 여행"')

    transaction_service.delete_transaction(db, tx.id)
    # 헤더 없는 파일도 마지막 칸(12번)을 태그로 읽는다
    transaction_import_service.import_csv(db, csv_text.split("\n", 1)[1], seeded_db["user"].id)
    [again] = _july(db)
    assert _names(again) == ["C#", "가족", "여행"]


def test_import_creates_tags_and_reuses_existing_by_case(seeded_db):
    db = seeded_db["db"]
    make_transaction(db, seeded_db["user"], seeded_db["food"], "1000", date(2026, 6, 1), tags=["Trip"])

    _import(seeded_db, "2026-07-05,지출,식비,5000,점심,#trip #회식", header=TAG_HEADER)

    [tx] = _july(db)
    assert _names(tx) == ["Trip", "회식"]  # 있는 태그는 원래 이름으로


def test_import_reads_english_tags_header(seeded_db):
    _import(seeded_db, "2026-07-05,지출,식비,5000,점심,여행", header="날짜,구분,카테고리,금액,메모,tags")
    [tx] = _july(seeded_db["db"])
    assert _names(tx) == ["여행"]


def test_merged_rows_union_their_tags(seeded_db):
    _import(
        seeded_db,
        "2026-07-05,지출,식비,8000,스타벅스,여행",
        "2026-07-05,지출,식비,4000,스타벅스 강남점,\"가족, 여행\"",
        header=TAG_HEADER,
    )
    [tx] = _july(seeded_db["db"])
    assert tx.amount == Decimal("12000")
    assert _names(tx) == ["가족", "여행"]


def test_tags_are_not_a_merge_key_and_reimport_backfills_only_empty_tags(seeded_db):
    db = seeded_db["db"]
    _import(seeded_db, "2026-07-05,지출,식비,5000,점심,", "2026-07-06,지출,식비,7000,저녁,기존", header=TAG_HEADER)

    result = _import(
        seeded_db, "2026-07-05,지출,식비,5000,점심,여행", "2026-07-06,지출,식비,7000,저녁,새태그", header=TAG_HEADER
    )

    assert result["created"] == 0
    assert result["updated"] == 1  # 태그가 없던 점심만 채운다
    lunch, dinner = sorted(_july(db), key=lambda t: t.transaction_date)
    assert _names(lunch) == ["여행"]
    assert _names(dinner) == ["기존"]


def test_reimport_tag_backfill_follows_to_linked_refund(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _import(seeded_db, "2026-07-05,지출,식비,5000,점심,", header=TAG_HEADER)
    [original] = _july(db)
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("1000"), transaction_date=date(2026, 7, 6)
    )
    db.commit()

    _import(seeded_db, "2026-07-05,지출,식비,5000,점심,여행", header=TAG_HEADER)

    db.refresh(refund)
    assert _names(db.get(type(original), original.id)) == ["여행"]
    assert _names(refund) == ["여행"]
