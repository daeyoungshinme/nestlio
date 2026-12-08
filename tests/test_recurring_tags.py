"""반복거래 태그 — 저장·수정(생략이면 유지)·자동 생성 거래로 복사·태그 합치기/삭제."""

from datetime import date
from decimal import Decimal

from app.services import recurring_service, tag_service


def _make(seeded_db, **kw):
    return recurring_service.create_recurring(
        seeded_db["db"],
        name="월세",
        category_id=seeded_db["rent"].id,
        amount=Decimal("800000"),
        frequency="monthly",
        start_date=date(2026, 7, 1),
        created_by=seeded_db["user"].id,
        **kw,
    )


def _names(obj) -> list[str]:
    return [tag.name for tag in obj.tags]


def test_create_and_update_keep_tags_unless_given(seeded_db):
    db = seeded_db["db"]
    recurring = _make(seeded_db, tags=["#집", "고정", "집"])
    assert _names(recurring) == ["고정", "집"]

    recurring_service.update_recurring(db, recurring.id, today=date(2026, 6, 1), amount=Decimal("900000"))
    assert _names(recurring) == ["고정", "집"]  # 생략하면 그대로
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 6, 1), tags=None)
    assert _names(recurring) == ["고정", "집"]  # null도 그대로

    recurring_service.update_recurring(db, recurring.id, today=date(2026, 6, 1), tags=["월세"])
    assert _names(recurring) == ["월세"]
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 6, 1), tags=[])
    assert recurring.tags == []


def test_generated_transactions_copy_tags(seeded_db):
    db = seeded_db["db"]
    recurring = _make(seeded_db, tags=["집"])

    [tx] = recurring_service.generate_due_transactions(db, today=date(2026, 7, 1))
    assert _names(tx) == ["집"]

    # 반복거래 태그를 바꿔도 이미 만든 거래는 그대로, 다음 회차부터 새 태그
    recurring_service.update_recurring(db, recurring.id, today=date(2026, 7, 2), tags=["주거"])
    [nxt] = recurring_service.generate_due_transactions(db, today=date(2026, 8, 1))
    db.refresh(tx)
    assert _names(tx) == ["집"]
    assert _names(nxt) == ["주거"]


def test_merge_and_delete_tag_move_recurring_links(seeded_db):
    db = seeded_db["db"]
    a = _make(seeded_db, tags=["집"])
    b = _make(seeded_db, tags=["집", "주거"])
    house, living = (t.id for t in sorted(b.tags, key=lambda t: t.name, reverse=True))  # 집, 주거

    tag_service.merge_tag(db, house, living)
    assert _names(db.get(type(a), a.id)) == ["주거"]
    assert _names(db.get(type(b), b.id)) == ["주거"]  # 이미 있으면 하나만

    tag_service.delete_tag(db, living)
    assert db.get(type(a), a.id).tags == []
