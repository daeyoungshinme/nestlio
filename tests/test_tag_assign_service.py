"""태그 일괄 붙이기·떼기 — 건너뛰기·원자성·환불 따라가기·상한."""

from datetime import date
from decimal import Decimal

import pytest

from app.models.tag import Tag
from app.models.transaction import Transaction
from app.services import tag_assign_service, tag_service, transaction_refund_service
from app.services.transaction_refund_service import RefundNotAllowedError
from tests.factories import make_transaction


def _names(db, tx_id: int) -> list[str]:
    return [t.name for t in db.get(Transaction, tx_id).tags]


def test_attach_creates_tag_and_skips_already_tagged(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    plain = make_transaction(db, user, food, "10000")
    tagged = make_transaction(db, user, food, "20000", tags=["가족", "제주여행"])
    income = make_transaction(db, user, seeded_db["salary"], "30000", type_="income")

    updated, tag = tag_assign_service.assign_tag(
        db, [plain.id, tagged.id, income.id, plain.id], " #제주여행 ", attach=True
    )

    assert (updated, tag.name) == (2, "제주여행")  # 이미 붙은 거래·중복 id는 세지 않는다
    assert _names(db, plain.id) == ["제주여행"]
    assert _names(db, tagged.id) == ["가족", "제주여행"]
    assert _names(db, income.id) == ["제주여행"]  # 태그는 지출만이 아니다
    assert db.query(Tag).filter(Tag.name == "제주여행").count() == 1


def test_remove_detaches_only_that_tag_and_unknown_name_is_404(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    a = make_transaction(db, user, food, tags=["가족", "여행"])
    b = make_transaction(db, user, food, tags=["가족"])

    updated, _ = tag_assign_service.assign_tag(db, [a.id, b.id], "여행", attach=False)

    assert updated == 1
    assert _names(db, a.id) == ["가족"]
    assert _names(db, b.id) == ["가족"]
    with pytest.raises(tag_service.TagNotFoundError):
        tag_assign_service.assign_tag(db, [a.id], "없는태그", attach=False)
    assert db.query(Tag).filter(Tag.name == "없는태그").count() == 0  # 떼기는 태그를 만들지 않는다


def test_missing_transaction_changes_nothing(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food)

    with pytest.raises(tag_assign_service.TagAssignTransactionNotFoundError):
        tag_assign_service.assign_tag(db, [tx.id, 99999], "여행", attach=True)

    db.rollback()
    assert _names(db, tx.id) == []


def test_over_limit_rejects_whole_batch(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    ok = make_transaction(db, user, food)
    full = make_transaction(db, user, food, tags=[f"t{i}" for i in range(tag_service.MAX_TAGS_PER_TRANSACTION)])

    with pytest.raises(tag_assign_service.TooManyTagsError):
        tag_assign_service.assign_tag(db, [ok.id, full.id], "여행", attach=True)

    db.rollback()
    assert _names(db, ok.id) == []


def test_linked_refund_follows_original_and_cannot_diverge_alone(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "10000", date(2026, 8, 1))
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    db.commit()

    # 환불만 골라 다른 태그를 붙일 수는 없다(원 거래를 따라간다)
    with pytest.raises(RefundNotAllowedError):
        tag_assign_service.assign_tag(db, [refund.id], "여행", attach=True)
    db.rollback()

    updated, _ = tag_assign_service.assign_tag(db, [original.id], "여행", attach=True)
    assert updated == 1
    assert _names(db, refund.id) == ["여행"]  # 따라간 환불

    # 원 거래와 함께 고르면 둘 다 바뀌고, 다시 떼면 환불도 따라 떼어진다
    updated, _ = tag_assign_service.assign_tag(db, [original.id, refund.id], "여행", attach=False)
    assert updated == 2
    assert _names(db, original.id) == [] and _names(db, refund.id) == []
