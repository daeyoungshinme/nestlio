from datetime import date
from decimal import Decimal

import pytest

from app.models.tag import Tag, transaction_tags
from app.models.transaction import Transaction
from app.services import tag_service, transaction_refund_service, transaction_service, transaction_trash_service
from tests.factories import make_transaction


def _names(tx: Transaction) -> list[str]:
    return [tag.name for tag in tx.tags]


def test_normalize_and_clean_names():
    assert tag_service.normalize_name("  #제주   여행 ") == "제주 여행"
    # 빈 이름은 버리고, 대소문자·#만 다른 이름은 처음 것 하나
    assert tag_service.clean_names(["Trip", "#trip", " ", "#", "병원"]) == ["Trip", "병원"]
    # 쉼표는 태그를 나누는 글자라 공백으로(남기면 CSV로 내보냈다 가져올 때 갈라진다), 이름 안의 #는 그대로
    assert tag_service.normalize_name("가족,여행，C#") == "가족 여행 C#"


def test_resolve_tags_rereads_a_tag_created_by_a_concurrent_save(seeded_db, monkeypatch):
    db = seeded_db["db"]
    [existing] = tag_service.resolve_tags(db, ["여행"])
    db.commit()
    # 처음 조회 때는 아직 없었고, 만들려는 순간 다른 저장이 먼저 만들어 고유 제약에 걸린 경우
    real_scalars = db.scalars
    calls = []

    def first_lookup_misses(stmt, *args, **kwargs):
        calls.append(stmt)
        return [] if len(calls) == 1 else real_scalars(stmt, *args, **kwargs)

    monkeypatch.setattr(db, "scalars", first_lookup_misses)

    [tag] = tag_service.resolve_tags(db, ["#여행"])

    assert tag.id == existing.id
    db.commit()  # savepoint만 되돌려 세션은 계속 쓸 수 있다
    assert db.query(Tag).count() == 1


def test_create_attaches_tags_and_reuses_existing_case_insensitively(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    first = make_transaction(db, user, food, tags=["Trip", "병원"])
    second = make_transaction(db, user, food, tags=["#trip"])

    assert _names(first) == ["Trip", "병원"]  # 이름순
    assert _names(second) == ["Trip"]  # 새 태그를 만들지 않는다
    assert db.query(Tag).count() == 2


def test_update_replaces_tags_and_omitting_keeps_them(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, tags=["여행"])

    tx = transaction_service.update_transaction(db, tx.id, description="메모만")
    assert _names(tx) == ["여행"]

    tx = transaction_service.update_transaction(db, tx.id, tags=["병원", "가족"])
    assert _names(tx) == ["가족", "병원"]

    tx = transaction_service.update_transaction(db, tx.id, tags=[])
    assert tx.tags == []
    # 거래에서 떼어도 태그는 남는다(설정에서 지운다)
    assert db.query(Tag).count() == 3


def test_refund_copies_and_follows_original_tags(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "10000", tags=["여행"])
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    assert _names(refund) == ["여행"]

    transaction_service.update_transaction(db, original.id, tags=["제주"])
    db.refresh(refund)
    assert _names(refund) == ["제주"]

    # 연결된 환불은 원 거래와 다른 태그로 바꿀 수 없다 — 지금 값을 그대로 보내는 것은 된다
    with pytest.raises(transaction_refund_service.RefundNotAllowedError):
        transaction_service.update_transaction(db, refund.id, tags=["딴것"])
    db.rollback()
    refund = transaction_service.update_transaction(db, refund.id, tags=["제주"], description="환불 메모")
    assert _names(refund) == ["제주"]


def test_refund_with_own_tags_does_not_follow(seeded_db):
    """원 거래와 다른 태그였던 환불(연결 전 따로 바꿔 둔 것 등)은 원 거래를 고쳐도 그대로다 — 다른 따라가는 칸과 같다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "10000", tags=["여행"])
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    refund.tags = tag_service.resolve_tags(db, ["따로"])
    db.commit()

    transaction_service.update_transaction(db, original.id, tags=["제주"])
    db.refresh(refund)
    assert _names(refund) == ["따로"]


def test_restore_reattaches_tags_and_recreates_deleted_tag(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, tags=["여행", "병원"])
    transaction_service.delete_transaction(db, tx.id, caller_id=user.id)
    assert db.query(transaction_tags).count() == 0  # 연결은 거래와 함께 사라진다
    hospital = db.query(Tag).filter(Tag.name == "병원").one()
    tag_service.delete_tag(db, hospital.id)

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id, caller_id=user.id)

    assert warnings == []
    assert _names(restored) == ["병원", "여행"]
    assert db.query(Tag).count() == 2


def test_restored_refund_takes_original_current_tags(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "10000", tags=["여행"])
    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    transaction_service.delete_transaction(db, refund.id, caller_id=user.id)
    transaction_service.update_transaction(db, original.id, tags=["제주"])

    restored, _ = transaction_trash_service.restore_deleted(db, refund.id, caller_id=user.id)

    assert restored.refund_of_id == original.id
    assert _names(restored) == ["제주"]


def test_list_counts_exclude_refunds(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "10000", tags=["여행"])
    make_transaction(db, user, food, tags=["여행", "병원"])
    transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    tag_service.resolve_tags(db, ["안씀"])
    db.commit()

    counts = {row["name"]: row["transaction_count"] for row in tag_service.list_tags(db)}
    assert counts == {"병원": 1, "안씀": 0, "여행": 2}


def test_rename_rejects_existing_name_and_merge_moves_links(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    both = make_transaction(db, user, food, tags=["여행", "여행가자"])
    only_source = make_transaction(db, user, food, tags=["여행가자"])
    trip, trip2 = (db.query(Tag).filter(Tag.name == name).one() for name in ("여행", "여행가자"))

    with pytest.raises(tag_service.TagNameConflictError):
        tag_service.rename_tag(db, trip2.id, " #여행 ")
    with pytest.raises(tag_service.InvalidTagNameError):
        tag_service.rename_tag(db, trip2.id, "#")
    assert tag_service.rename_tag(db, trip.id, "Travel").name == "Travel"
    # 대소문자만 바꾸는 것은 자기 자신이라 된다
    assert tag_service.rename_tag(db, trip.id, "travel").name == "travel"

    merged = tag_service.merge_tag(db, trip2.id, trip.id)

    assert merged.name == "travel"
    assert db.get(Tag, trip2.id) is None
    assert _names(db.get(Transaction, both.id)) == ["travel"]  # 둘 다 붙어 있던 거래는 하나만
    assert _names(db.get(Transaction, only_source.id)) == ["travel"]
    with pytest.raises(tag_service.InvalidTagNameError):
        tag_service.merge_tag(db, trip.id, trip.id)
    with pytest.raises(tag_service.TagNotFoundError):
        tag_service.merge_tag(db, trip2.id, trip.id)


def test_delete_tag_keeps_transactions(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, tags=["여행"])
    tag_service.delete_tag(db, tx.tags[0].id)

    assert db.get(Transaction, tx.id).tags == []
    with pytest.raises(tag_service.TagNotFoundError):
        tag_service.delete_tag(db, 999)


def test_summary_nets_refunds_separates_savings_and_counts_each_tag(seeded_db):
    from app.models.category import Category

    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    savings = Category(name="적금", type="fixed", is_savings=True, color="#000", sort_order=9)
    db.add(savings)
    db.commit()
    original = make_transaction(db, user, food, "10000", date(2026, 8, 1), tags=["여행", "가족"])
    transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("3000"), transaction_date=date(2026, 8, 2)
    )
    make_transaction(db, user, savings, "50000", date(2026, 8, 3), tags=["여행"])
    make_transaction(db, user, salary, "20000", date(2026, 8, 4), type_="income", tags=["여행"])
    make_transaction(db, user, food, "99000", date(2026, 7, 31), tags=["여행"])  # 기간 밖
    tag_service.resolve_tags(db, ["안씀"])
    db.commit()

    rows = tag_service.summary(db, date(2026, 8, 1), date(2026, 8, 31))

    assert [(r["name"], r["expense"], r["savings"], r["income"], r["transaction_count"]) for r in rows] == [
        ("가족", Decimal("7000"), 0, 0, 1),
        ("여행", Decimal("7000"), Decimal("50000"), Decimal("20000"), 3),
    ]
    assert {r["name"] for r in tag_service.summary(db)} == {"가족", "여행"}  # 기간을 비우면 전체 기간
    assert next(r for r in tag_service.summary(db) if r["name"] == "여행")["expense"] == Decimal("106000")
