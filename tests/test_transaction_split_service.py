"""거래 나누기 — 조각이 원 거래에서 가져오는 칸, 거부 조건, 그리고 "한 번에 낸 돈"을 알아야 하는 곳(CSV·중복·가게별·추론)."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.transaction import Transaction
from app.services import (
    account_service,
    card_service,
    merchant_spending_service,
    transaction_duplicate_service,
    transaction_import_inference,
    transaction_import_service,
    transaction_refund_service,
    transaction_service,
    transaction_split_service,
    transaction_trash_service,
)
from app.services.transaction_split_service import InvalidSplitError, SplitNotAllowedError, SplitPart
from app.services.transaction_validation import InvalidCategoryKindError
from tests.factories import make_transaction, make_user

DAY = date(2026, 8, 10)


@pytest.fixture
def goods(seeded_db):
    category = Category(name="생활용품", type="variable")
    seeded_db["db"].add(category)
    seeded_db["db"].commit()
    return category


def _split(db, tx, *parts):
    return transaction_split_service.split(
        db, tx.id, expected_amount=tx.amount, parts=[SplitPart(c.id, Decimal(a), *memo) for c, a, *memo in parts]
    )


def test_pieces_copy_everything_but_category_and_amount(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("100000"))
    card = card_service.create_card(db, "내 카드", "credit", account.id, owner_user_id=user.id)
    tx = make_transaction(
        db, user, food, "87000", DAY, description="이마트", card_id=card.id, owner_user_id=user.id, tags=["장보기"]
    )

    original, plain, named = _split(db, tx, (goods, "20000"), (goods, "7000", "세제"))

    assert (original.id, original.amount, original.category_id) == (tx.id, Decimal("60000"), food.id)
    assert (plain.amount, plain.description, named.description) == (Decimal("20000"), "이마트", "세제")
    for piece in (plain, named):
        assert piece.category_id == goods.id
        assert piece.split_of_id == tx.id
        assert [t.name for t in piece.tags] == ["장보기"]
        for field in ("user_id", "owner_user_id", "transaction_date", "account_id", "card_id", "payment_method", "created_at"):
            assert getattr(piece, field) == getattr(original, field)


def test_splitting_a_piece_again_points_to_the_first_transaction(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY)
    _, piece = _split(db, tx, (goods, "27000"))

    _, again = _split(db, piece, (food, "7000"))

    assert (piece.amount, again.split_of_id) == (Decimal("20000"), tx.id)


def test_rejected_splits_change_nothing(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    saving = Category(name="저축", type="fixed", is_savings=True)
    salary = Category(name="급여", type="fixed", kind="income")
    db.add_all([saving, salary])
    db.commit()
    tx = make_transaction(db, user, food, "30000", DAY)

    for parts in [((goods, "0"),), ((goods, "30000"),), ((goods, "20000"), (food, "10000")), ((saving, "1000"),)]:
        with pytest.raises(InvalidSplitError):
            _split(db, tx, *parts)
    with pytest.raises(InvalidCategoryKindError):
        _split(db, tx, (salary, "1000"))
    with pytest.raises(SplitNotAllowedError, match="금액이 바뀌었어요"):
        transaction_split_service.split(
            db, tx.id, expected_amount=Decimal("29000"), parts=[SplitPart(goods.id, Decimal("1000"))]
        )
    for other in (
        make_transaction(db, user, saving, "30000", DAY),
        make_transaction(db, user, salary, "30000", DAY, type_="income"),
    ):
        with pytest.raises(SplitNotAllowedError):
            _split(db, other, (goods, "1000"))
    assert transaction_split_service.split(db, 99999, expected_amount=Decimal("1"), parts=[]) is None
    assert db.query(Transaction).count() == 3
    assert db.get(Transaction, tx.id).amount == Decimal("30000")


def test_refunded_amount_must_stay_on_the_original(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", DAY)
    refund = transaction_refund_service.create_refund(
        db, tx.id, user_id=user.id, amount=Decimal("10000"), transaction_date=DAY
    )
    with pytest.raises(SplitNotAllowedError, match="환불로 기록"):
        _split(db, tx, (goods, "20001"))
    with pytest.raises(SplitNotAllowedError):
        _split(db, refund, (goods, "1000"))

    assert _split(db, tx, (goods, "20000"))[0].amount == Decimal("10000")


def test_reimporting_the_same_file_does_not_bring_the_split_amount_back(seeded_db, goods):
    db, user = seeded_db["db"], seeded_db["user"]
    csv_text = "2026-08-10,지출,식비,87000,이마트\n2026-08-10,지출,식비,60000,주유소\n"
    transaction_import_service.import_csv(db, csv_text, user.id)
    mart = db.query(Transaction).filter_by(description="이마트").one()
    _split(db, mart, (goods, "20000"), (goods, "7000", "세제"))

    again = transaction_import_service.import_csv(db, csv_text, user.id)

    assert (again["created"], len(again["skipped"])) == (0, 2)
    # 내보낸 파일(조각마다 한 줄)을 다시 올려도 그대로다
    exported = transaction_import_service.export_csv(db.query(Transaction).all())
    assert transaction_import_service.import_csv(db, exported, user.id)["created"] == 0
    # 금액이 다르면 새 거래다
    other = transaction_import_service.import_csv(db, "2026-08-10,지출,식비,86000,이마트\n", user.id)
    assert other["created"] == 1


def test_reimport_fills_blank_owner_on_every_piece(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY, description="이마트")
    _split(db, tx, (goods, "27000"))

    result = transaction_import_service.import_csv(
        db, f"2026-08-10,지출,식비,87000,이마트,,,,{user.display_name}\n", user.id
    )

    assert (result["created"], result["updated"], result["skipped"]) == (0, 2, [])
    assert {t.owner_user_id for t in db.query(Transaction)} == {user.id}


def test_pieces_are_not_offered_as_duplicates_of_each_other(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", DAY, description="이마트")
    _split(db, tx, (goods, "10000"), (goods, "10000"))
    assert transaction_duplicate_service.find_pairs(db, today=DAY) == ([], 0)

    make_transaction(db, make_user(db), goods, "10000", DAY, description="마트")  # 배우자가 따로 적은 것은 여전히 묻는다
    assert transaction_duplicate_service.find_pairs(db, today=DAY)[1] == 1


def test_store_spending_counts_one_visit(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY, description="이마트")
    _, piece = _split(db, tx, (goods, "27000", "세제"))
    transaction_refund_service.create_refund(
        db, piece.id, user_id=user.id, amount=Decimal("7000"), transaction_date=DAY
    )

    [item] = merchant_spending_service.build(db, "2026-08", 1)["items"]

    assert (item["name"], item["amount"], item["count"], item["category_name"]) == ("이마트", Decimal("80000"), 1, "식비")


def test_store_spending_for_one_person_keeps_a_piece_moved_to_them(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = make_user(db)
    tx = make_transaction(db, user, food, "87000", DAY, description="이마트", owner_user_id=user.id)
    _, piece = _split(db, tx, (goods, "27000"))
    transaction_service.update_transaction(db, piece.id, owner_user_id=spouse.id)

    [item] = merchant_spending_service.build(db, "2026-08", 1, owner=spouse.id)["items"]

    assert (item["amount"], item["count"]) == (Decimal("27000"), 1)


def test_memo_keeps_suggesting_the_original_category(seeded_db, goods):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY, description="이마트")
    _split(db, tx, (goods, "1000"), (goods, "2000"), (goods, "3000"))

    index = transaction_import_inference.build_memo_index(db)
    found = transaction_import_inference.infer_category(
        index, "expense", "이마트", {c.id: c for c in db.query(Category)}
    )

    assert found.id == food.id


@pytest.mark.parametrize("original_exists", [True, False])
def test_restoring_a_piece_links_it_only_while_the_original_exists(seeded_db, goods, original_exists):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY)
    _, piece = _split(db, tx, (goods, "27000"))
    tx_id, piece_id = tx.id, piece.id
    transaction_service.delete_transaction(db, piece_id)
    if not original_exists:
        transaction_service.delete_transaction(db, tx_id)

    restored, _ = transaction_trash_service.restore_deleted(db, piece_id)

    assert restored.amount == Decimal("27000")
    assert restored.split_of_id == (tx_id if original_exists else None)


def test_split_clears_foreign_amount_on_original_and_pieces(seeded_db, goods):
    """외화 금액은 나눈 원화와 맞지 않는다 — 원 거래도 조각도 비운다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "87000", DAY, foreign_currency="JPY", foreign_amount=Decimal("9500"))

    original, piece = _split(db, tx, (goods, "20000"))

    assert (original.foreign_currency, original.foreign_amount) == (None, None)
    assert (piece.foreign_currency, piece.foreign_amount) == (None, None)
