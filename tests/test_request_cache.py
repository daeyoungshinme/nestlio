"""app/services/request_cache.py — 화면 응답 하나 안에서만 같은 조회를 한 번으로."""

from decimal import Decimal

from app.services import request_cache, savings_product_service, user_service, user_setting_service


def test_memoized_reads_once_inside_scope_and_every_time_outside(seeded_db, count_selects):
    db = seeded_db["db"]

    with count_selects() as outside:
        user_service.list_users(db)
        user_service.list_users(db)
    with count_selects() as inside, request_cache.scope():
        user_service.list_users(db)
        user_service.all_users(db)
        user_service.list_users(db)

    assert outside[0] == 2
    assert inside[0] == 1


def test_scope_ends_with_the_block_so_later_writes_are_seen(seeded_db):
    db = seeded_db["db"]
    with request_cache.scope():
        assert savings_product_service.list_products(db) == []

    savings_product_service.create_product(db, "적금", Decimal("0"), Decimal("100000"))

    with request_cache.scope():
        assert [p.name for p in savings_product_service.list_products(db)] == ["적금"]


def test_nested_scope_shares_the_outer_cache(seeded_db, count_selects):
    db = seeded_db["db"]
    with count_selects() as n, request_cache.scope():
        user_service.list_users(db)
        with request_cache.scope():
            user_service.list_users(db)
        user_service.list_users(db)
    assert n[0] == 1


def test_list_results_are_copies_so_one_caller_cannot_change_anothers(seeded_db):
    db = seeded_db["db"]
    with request_cache.scope():
        first = user_service.list_users(db)
        first.clear()
        assert len(user_service.list_users(db)) == 1


def test_settings_saved_inside_scope_are_read_back(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with request_cache.scope():
        assert user_setting_service.get_shared_setting(db, "k1") is None
        user_setting_service.set_shared_setting(db, "k1", "v1", user.id)
        assert user_setting_service.get_shared_setting(db, "k1") == "v1"


def test_settings_are_read_in_one_query_inside_scope(seeded_db, count_selects):
    db, user = seeded_db["db"], seeded_db["user"]
    user_setting_service.set_shared_settings(db, {"a": "1", "b": "2"}, user.id)

    with count_selects() as n, request_cache.scope():
        assert user_setting_service.get_shared_setting(db, "a") == "1"
        assert user_setting_service.get_shared_settings(db, ["b", "missing"]) == {"b": "2"}
        assert user_setting_service.get_shared_setting(db, "missing", "기본") == "기본"
    assert n[0] == 1


def test_emergency_fund_balance_sums_active_emergency_products_or_none(seeded_db):
    db = seeded_db["db"]
    assert savings_product_service.get_emergency_fund_balance(db) is None

    savings_product_service.create_product(db, "비상금1", Decimal("100"), Decimal("0"), product_type="emergency_fund")
    savings_product_service.create_product(db, "비상금2", Decimal("50"), Decimal("0"), product_type="emergency_fund")
    savings_product_service.create_product(db, "적금", Decimal("999"), Decimal("0"))

    assert savings_product_service.get_emergency_fund_balance(db) == Decimal("150")


def test_same_call_written_differently_shares_one_key():
    """코칭은 평균을 기본값을 생략해, 예산은 `type_="expense"`를 적어 불렀다 — 키가 갈려 같은 달을 두 번 읽었다."""
    calls = []

    @request_cache.memoized
    def average(db, anchor, months=3, type_="expense", *, active_months_only=False):
        calls.append(1)
        return {anchor: months}

    db = object()
    with request_cache.scope():
        average(db, "2026-07", months=3, active_months_only=True)
        average(db, "2026-07", 3, type_="expense", active_months_only=True)
        average(db, anchor="2026-07", active_months_only=True)
        average(db, "2026-07", months=6, active_months_only=True)
    assert len(calls) == 2


def test_dict_and_list_arguments_key_by_content_and_unhashable_ones_are_not_cached():
    calls = []

    @request_cache.memoized
    def totals(db, ids, **filters):
        calls.append(1)
        return len(calls)

    db = object()
    with request_cache.scope():
        assert totals(db, [1, 2], tag_id=3) == totals(db, [1, 2], tag_id=3) == 1
        assert totals(db, [1, 2], tag_id=4) == 2
        # 내용으로도 키를 못 만드는 인자는 기억하지 않고 그냥 부른다(TypeError로 화면이 죽지 않게).
        assert totals(db, [1], owner={1, 2}) == 3
        assert totals(db, [1], owner={1, 2}) == 4
