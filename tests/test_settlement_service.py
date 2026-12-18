"""부부 정산 — 누가 냈나(결제계좌 → 카드 명의자), 공통 반반·개인 전액, 공동·모름 제외, 환불 차감, 정산 기록·차액."""

import uuid
from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.category import Category
from app.services import account_service, card_service, settlement_service, transaction_refund_service, user_service
from tests.factories import make_transaction, make_user

YM = "2026-07"
NOW = datetime(2026, 7, 31, 21, 0)


@pytest.fixture
def household(seeded_db):
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    mine = account_service.create_account(db, "내 월급통장", "bank", Decimal("0"), owner_user_id=me.id)
    theirs = account_service.create_account(db, "배우자 월급통장", "bank", Decimal("0"), owner_user_id=spouse.id)
    joint = account_service.create_account(db, "생활비 통장", "bank", Decimal("0"))
    return {**seeded_db, "me": me, "spouse": spouse, "mine": mine, "theirs": theirs, "joint": joint}


def _spend(h, amount, *, account=None, card=None, owner=None, day=5, category=None):
    return make_transaction(
        h["db"], h["me"], category or h["food"], str(amount), date(2026, 7, day),
        account_id=account.id if account else None, card_id=card.id if card else None,
        owner_user_id=owner.id if owner else None,
    )


def _transfer(result):
    t = result["transfer"]
    return None if t is None else (t.from_user_id, t.to_user_id, t.amount)


def test_common_split_half_and_personal_paid_by_spouse_in_full(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    _spend(h, 30000, account=h["mine"])  # 공통을 내가 냄 → 배우자가 15,000
    _spend(h, 7000, account=h["theirs"], owner=me)  # 내 지출을 배우자 돈으로 → 내가 7,000
    _spend(h, 5000, account=h["mine"], owner=me)  # 내 지출을 내 돈으로 → 없음
    _spend(h, 9000, account=h["joint"])  # 공동 통장 → 없음

    result = settlement_service.build(h["db"], YM)

    assert result["available"] is True
    assert _transfer(result) == (spouse.id, me.id, Decimal("8000"))  # 15,000 - 7,000
    assert sorted(item["owed_amount"] for item in result["items"]) == [Decimal("7000"), Decimal("15000")]
    assert result["unknown_count"] == 0


def test_card_payer_is_payment_account_owner_then_card_owner(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    # 배우자 명의 카드지만 결제계좌가 공동 통장 → 공동이 낸 것
    joint_card = card_service.create_card(h["db"], "가족카드", "credit", h["joint"].id, owner_user_id=spouse.id)
    # 결제계좌 없는 배우자 카드 → 카드 명의자
    loose_card = card_service.create_card(h["db"], "배우자 카드", "credit", None, owner_user_id=spouse.id)
    _spend(h, 10000, card=joint_card)
    _spend(h, 4000, card=loose_card)

    assert _transfer(settlement_service.build(h["db"], YM)) == (me.id, spouse.id, Decimal("2000"))


def test_unknown_payer_common_is_counted_not_settled_and_savings_excluded(household):
    h = household
    _spend(h, 12000)  # 결제 정보 없는 공통
    _spend(h, 3000, owner=h["me"])  # 결제 정보 없는 개인 — 세지 않는다
    h["db"].add(Category(name="적금", type="fixed", color="#000000", is_savings=True))
    h["db"].commit()
    savings = h["db"].query(Category).filter_by(name="적금").one()
    _spend(h, 100000, account=h["mine"], category=savings)  # 저축은 정산 밖

    result = settlement_service.build(h["db"], YM)

    assert result["transfer"] is None and result["items"] == []
    assert (result["unknown_count"], result["unknown_amount"]) == (1, Decimal("12000"))


def test_refund_reduces_what_is_owed_and_odd_amount_rounds(household):
    h = household
    original = _spend(h, 10001, account=h["mine"])
    transaction_refund_service.create_refund(
        h["db"], original.id, user_id=h["me"].id, amount=Decimal("4001"), transaction_date=date(2026, 7, 6)
    )
    h["db"].commit()

    # 10,001/2 → 5,000(원 단위 반올림, 짝수 반올림), 환불 -4,001/2 → -2,000
    assert _transfer(settlement_service.build(h["db"], YM)) == (h["spouse"].id, h["me"].id, Decimal("3000"))


def test_not_available_without_two_people(seeded_db):
    result = settlement_service.build(seeded_db["db"], YM)
    assert result["available"] is False and result["transfer"] is None


def test_removed_spouse_makes_it_unavailable(household):
    h = household
    _spend(h, 10000, account=h["mine"])
    user_service.remove_user(h["db"], h["spouse"], h["me"], now=NOW)

    assert settlement_service.build(h["db"], YM)["available"] is False


def test_settle_records_and_reports_change_since(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    _spend(h, 20000, account=h["mine"])
    seen = settlement_service.Transfer(spouse.id, me.id, Decimal("10000"))

    result = settlement_service.settle(h["db"], YM, seen, user_id=me.id, now=NOW)
    assert result["settled"]["amount"] == Decimal("10000") and result["remaining"] is None

    # 정산한 뒤 배우자가 내 몫을 대신 낸 거래가 생기면 차액만 알린다
    _spend(h, 16000, account=h["theirs"], owner=me, day=20)
    after = settlement_service.build(h["db"], YM)
    assert _transfer(after) == (me.id, spouse.id, Decimal("6000"))
    remaining = after["remaining"]
    assert (remaining.from_user_id, remaining.to_user_id, remaining.amount) == (me.id, spouse.id, Decimal("16000"))

    # 화면이 본 금액이 낡았으면 409
    with pytest.raises(settlement_service.SettlementChangedError):
        settlement_service.settle(h["db"], YM, seen, user_id=me.id, now=NOW)

    assert settlement_service.unsettle(h["db"], YM, user_id=me.id)["settled"] is None


def test_settle_needs_something_to_send(household):
    h = household
    with pytest.raises(settlement_service.SettlementChangedError):
        settlement_service.settle(
            h["db"], YM, settlement_service.Transfer(h["spouse"].id, h["me"].id, Decimal("1")), user_id=h["me"].id, now=NOW
        )


def test_pending_message_names_who_sends_and_reports_change_after_settling(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    assert settlement_service.pending_message(h["db"], YM) is None  # 보낼 돈 없음

    _spend(h, 30000, account=h["mine"])
    msg = settlement_service.pending_message(h["db"], YM)
    assert msg == f"7월 부부 정산 — {spouse.display_name}님이 {me.display_name}님에게 15,000원을 보내면 끝나요."

    settlement_service.settle(h["db"], YM, settlement_service.Transfer(spouse.id, me.id, Decimal("15000")), user_id=me.id, now=NOW)
    assert settlement_service.pending_message(h["db"], YM) is None  # 정산 끝

    _spend(h, 4000, account=h["mine"], day=25)
    assert settlement_service.pending_message(h["db"], YM) == (
        f"7월 정산 뒤 거래가 바뀌었어요 — {spouse.display_name}님이 {me.display_name}님에게 2,000원을 더 보내면 돼요."
    )


def test_joint_sources_group_ownerless_accounts_and_cards(household):
    h = household
    # 결제계좌가 공동 통장인 카드 → 공동 통장으로 묶인다(카드가 아니라 결제계좌가 낸 것)
    family_card = card_service.create_card(h["db"], "가족카드", "credit", h["joint"].id, owner_user_id=h["spouse"].id)
    # 결제계좌도 명의자도 없는 카드 → 카드 자체
    loose_card = card_service.create_card(h["db"], "체크카드", "debit", None)
    _spend(h, 9000, account=h["joint"])
    _spend(h, 6000, card=family_card, owner=h["me"])  # 개인 지출이어도 공동 돈이면 정산 밖
    _spend(h, 2000, card=loose_card)
    _spend(h, 30000, account=h["mine"])  # 정산 대상 — 공동 목록엔 없다

    result = settlement_service.build(h["db"], YM)

    assert [(s["kind"], s["id"], s["name"], s["count"], s["amount"]) for s in result["joint_sources"]] == [
        ("account", h["joint"].id, "생활비 통장", 2, Decimal("15000")),
        ("card", loose_card.id, "체크카드", 1, Decimal("2000")),
    ]
    assert _transfer(result)[2] == Decimal("15000")


def test_record_from_a_previous_spouse_is_ignored(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    _spend(h, 20000, account=h["mine"])
    settlement_service.settle(h["db"], YM, settlement_service.Transfer(spouse.id, me.id, Decimal("10000")), user_id=me.id, now=NOW)

    user_service.remove_user(h["db"], spouse, me, now=NOW)
    newcomer = make_user(h["db"], email="new@example.com")
    result = settlement_service.build(h["db"], YM)

    # 공통 20,000원을 내가 냈다 → 새 배우자가 10,000원. 옛 기록을 섞으면 방향이 뒤집힌 "차액"이 나온다.
    assert _transfer(result) == (newcomer.id, me.id, Decimal("10000"))
    assert result["settled"] is None and result["remaining"] is None


def test_share_applies_from_its_month_until_the_next_change(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    for day_month in (date(2026, 6, 5), date(2026, 7, 5), date(2026, 9, 5)):
        make_transaction(h["db"], me, h["food"], "10000", day_month, account_id=h["mine"].id)  # 공통을 내가 냄

    # 7월부터 내가 60%, 배우자 40% → 배우자 몫 4,000원
    result = settlement_service.set_share(h["db"], "2026-07", me.id, 60, user_id=me.id)
    assert _transfer(result) == (spouse.id, me.id, Decimal("4000"))
    assert {s["user_id"]: s["pct"] for s in result["shares"]} == {me.id: 60, spouse.id: 40}
    assert result["share_since"] == "2026-07"

    june = settlement_service.build(h["db"], "2026-06")  # 정하기 전 달은 반반 그대로
    assert _transfer(june)[2] == Decimal("5000") and june["share_since"] is None

    # 9월부터는 배우자가 70% 부담 — 8월까지는 7월 비율, 9월부터 새 비율
    settlement_service.set_share(h["db"], "2026-09", spouse.id, 70, user_id=spouse.id)
    assert settlement_service.build(h["db"], "2026-08")["share_since"] == "2026-07"
    assert _transfer(settlement_service.build(h["db"], "2026-09")) == (spouse.id, me.id, Decimal("7000"))


def test_share_changes_settled_month_into_remaining_and_rejects_outsiders(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    _spend(h, 20000, account=h["mine"])
    settlement_service.settle(h["db"], YM, settlement_service.Transfer(spouse.id, me.id, Decimal("10000")), user_id=me.id, now=NOW)

    after = settlement_service.set_share(h["db"], YM, spouse.id, 70, user_id=me.id)
    remaining = after["remaining"]
    assert (remaining.from_user_id, remaining.to_user_id, remaining.amount) == (spouse.id, me.id, Decimal("4000"))

    with pytest.raises(settlement_service.SettlementShareUserError):  # 가구 밖 사람
        settlement_service.set_share(h["db"], YM, uuid.uuid4(), 50, user_id=me.id)


def test_share_of_a_previous_spouse_is_ignored(household):
    h = household
    me, spouse = h["me"], h["spouse"]
    settlement_service.set_share(h["db"], YM, spouse.id, 80, user_id=me.id)
    user_service.remove_user(h["db"], spouse, me, now=NOW)
    make_user(h["db"], email="new@example.com")
    _spend(h, 10000, account=h["mine"])

    result = settlement_service.build(h["db"], YM)
    assert result["share_since"] is None and _transfer(result)[2] == Decimal("5000")

def test_joint_sources_skip_accounts_set_up_as_shared(household):
    """통장 구성에서 공동 생활비·고정비 통장으로 정한 계좌는 일부러 공동이라 알리지 않는다 — 정산에서 빠지는 건 같다."""
    h = household
    living = account_service.create_account(h["db"], "공동 생활비", "bank", Decimal("0"), role="living")
    fixed = account_service.create_account(h["db"], "공동 고정비", "bank", Decimal("0"), role="fixed")
    card = card_service.create_card(h["db"], "생활비 카드", "debit", living.id)
    _spend(h, 9000, account=living)
    _spend(h, 4000, card=card)  # 결제계좌가 공동 생활비 통장인 카드
    _spend(h, 50000, account=fixed)
    _spend(h, 3000, account=h["joint"])  # 용도를 안 정한 명의자 없는 통장은 그대로 알린다

    result = settlement_service.build(h["db"], YM)

    assert [(s["id"], s["amount"]) for s in result["joint_sources"]] == [(h["joint"].id, Decimal("3000"))]
    assert result["transfer"] is None
