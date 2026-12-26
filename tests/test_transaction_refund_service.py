"""환불(금액이 음수인 지출) — 생성·수정·삭제·되돌리기 규칙과, 음수가 닿는 집계·알림·CSV."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from app.models.category import Category
from app.models.notification_log import NotificationLog
from app.models.transaction import Transaction
from app.services import (
    account_service,
    allowance_service,
    budget_service,
    card_deduction_service,
    card_service,
    email_templates,
    expense_project_service,
    notification_inbox_service,
    transaction_import_inference,
    transaction_import_service,
    transaction_refund_service,
    transaction_report_service,
    transaction_service,
    transaction_trash_service,
)
from app.services.spending_review_service import CategoryMeta, TxRow, small_frequent_opportunities
from tests.factories import make_transaction, make_user

AUG1, AUG31 = date(2026, 8, 1), date(2026, 8, 31)


def _refund(db, tx, user, amount, day=date(2026, 8, 10), **kw):
    return transaction_refund_service.create_refund(
        db, tx.id, user_id=user.id, amount=Decimal(amount), transaction_date=day, **kw
    )


def _saving_category(db):
    category = Category(name="저축", type="fixed", is_savings=True)
    db.add(category)
    db.commit()
    return category


def test_refund_copies_original_and_reduces_every_total(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("100000"))
    card = card_service.create_card(db, "내 카드", "credit", account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", description="마트", card_id=card.id, owner_user_id=user.id)
    card_service.deactivate_card(db, card.id)  # 비활성 카드여도 원 거래 값을 그대로 쓴다

    refund = _refund(db, tx, user, "10000")

    assert refund.amount == Decimal("-10000")
    assert (refund.category_id, refund.card_id, refund.account_id) == (food.id, card.id, account.id)
    assert (refund.payment_method, refund.owner_user_id, refund.description) == ("credit_card", user.id, "마트")
    assert refund.refund_of_id == tx.id
    db.refresh(tx)
    assert tx.refunded_amount == 10000
    assert transaction_report_service.period_totals(db, AUG1, AUG31)["expense"] == 20000
    assert account_service.balances_for(db, [account.id])[account.id] == 80000
    assert allowance_service.spent_by_owner(db, AUG1, AUG31)[user.id] == 20000
    person = card_deduction_service.build(db, 2026, date(2026, 12, 3))["people"][0]
    assert person["usage"]["credit"] == 20000


def test_refund_total_cannot_exceed_original(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    first = _refund(db, tx, user, "20000")
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError, match="10,000원"):
        _refund(db, tx, user, "10001")
    _refund(db, tx, user, "10000")
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError):
        transaction_service.update_transaction(db, first.id, amount=Decimal("20001"))
    updated = transaction_service.update_transaction(db, first.id, amount=Decimal("15000"), description="일부만")
    assert updated.amount == Decimal("-15000")  # 화면은 양수로 보낸다


def test_refund_rejects_wrong_targets(seeded_db):
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    expense = make_transaction(db, user, food, "30000")
    refund = _refund(db, expense, user, "1000")
    income = make_transaction(db, user, salary, "30000", type_="income")
    saving = make_transaction(db, user, _saving_category(db), "30000")
    for target in (refund, income, saving):
        with pytest.raises(transaction_refund_service.RefundNotAllowedError):
            _refund(db, target, user, "100")
    with pytest.raises(transaction_refund_service.InvalidRefundAmountError):
        _refund(db, expense, user, "0")
    assert transaction_refund_service.create_refund(
        db, 99999, user_id=user.id, amount=Decimal("1"), transaction_date=AUG1
    ) is None


def test_refund_must_stay_non_savings_expense(seeded_db):
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    saving = _saving_category(db)
    tx = make_transaction(db, user, food, "30000")
    refund = _refund(db, tx, user, "20000")
    for target in (tx, refund):
        for fields in ({"type": "income", "category_id": salary.id}, {"category_id": saving.id}):
            with pytest.raises(transaction_refund_service.RefundNotAllowedError):
                transaction_service.update_transaction(db, target.id, **fields)
            db.rollback()
    with pytest.raises(transaction_refund_service.InvalidRefundAmountError):
        transaction_service.update_transaction(db, refund.id, amount=Decimal("0"))
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError):
        transaction_service.update_transaction(db, tx.id, amount=Decimal("19999"))
    assert transaction_service.update_transaction(db, tx.id, amount=Decimal("20000")).amount == 20000


def test_changing_original_category_moves_its_refunds(seeded_db):
    """안 옮기면 옛 카테고리에 환불만 남아 마이너스가 된다. 따로 바꿔 둔 환불은 건드리지 않는다."""
    db, user, food, events, rent = (seeded_db[k] for k in ("db", "user", "food", "events", "rent"))
    tx = make_transaction(db, user, food, "30000")
    same, moved = _refund(db, tx, user, "1000"), _refund(db, tx, user, "2000")
    moved.category_id = rent.id  # 연결된 환불은 이제 따로 못 바꾸지만, 그 규칙 전에 바꿔 둔 데이터
    db.commit()

    transaction_service.update_transaction(db, tx.id, category_id=events.id, owner_user_id=user.id)

    db.expire_all()
    assert (same.category_id, same.owner_user_id) == (events.id, user.id)
    assert moved.category_id == rent.id


def test_deleting_original_keeps_refund_unlinked(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund = _refund(db, tx, user, "10000")
    transaction_service.delete_transaction(db, tx.id)
    db.expire_all()
    assert db.get(Transaction, refund.id).refund_of_id is None
    # 연결이 풀린 환불도 환불로 다룬다(부호 유지)
    assert transaction_service.update_transaction(db, refund.id, amount=Decimal("5000")).amount == -5000


def test_restoring_original_relinks_its_refunds(seeded_db):
    """안 이으면 되살린 지출의 환불 합이 0으로 보여 같은 지출을 또 환불할 수 있다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    small, large = _refund(db, tx, user, "5000"), _refund(db, tx, user, "20000")
    make_transaction(db, user, food, "1000")  # SQLite가 지운 id를 다시 쓰지 않게
    transaction_service.delete_transaction(db, tx.id)

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)

    db.expire_all()
    assert (restored.refunded_amount, warnings) == (25000, [])
    assert {small.refund_of_id, large.refund_of_id} == {tx.id}
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError):
        _refund(db, restored, user, "5001")


def test_restoring_original_skips_refunds_that_no_longer_fit(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    small, large = _refund(db, tx, user, "5000"), _refund(db, tx, user, "20000")
    gone = _refund(db, tx, user, "1000")
    make_transaction(db, user, food, "1000")
    transaction_service.delete_transaction(db, tx.id)
    transaction_service.update_transaction(db, large.id, amount=Decimal("28000"))  # 연결 없이 고친 환불
    transaction_service.delete_transaction(db, gone.id)  # 그 사이 지운 환불은 조용히 건너뛴다

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)

    db.expire_all()
    assert (small.refund_of_id, large.refund_of_id) == (tx.id, None)  # 작은 것부터 원 금액 안에서
    assert restored.refunded_amount == 5000
    assert warnings == ["환불 1건은 원래 지출과 다시 잇지 못했어요."]


def test_changing_original_card_moves_its_refunds(seeded_db):
    """환불은 원 거래의 계좌·카드로 돌아온다 — 안 따라가면 옛 계좌 잔액이 부풀고 카드 공제 누계가 엇갈린다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    old_account = account_service.create_account(db, "A", "bank", Decimal("0"))
    new_account = account_service.create_account(db, "B", "bank", Decimal("0"))
    old_card = card_service.create_card(db, "A 카드", "credit", old_account.id, owner_user_id=user.id)
    new_card = card_service.create_card(db, "B 카드", "debit", new_account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", card_id=old_card.id)
    refund = _refund(db, tx, user, "10000")

    transaction_service.update_transaction(db, tx.id, card_id=new_card.id)

    db.expire_all()
    assert (refund.card_id, refund.account_id, refund.payment_method) == (new_card.id, new_account.id, "debit_card")
    assert account_service.balances_for(db, [old_account.id])[old_account.id] == 0
    assert account_service.balances_for(db, [new_account.id])[new_account.id] == -20000


def test_linked_refund_cannot_move_away_from_original(seeded_db):
    db, user, food, rent = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["rent"]
    tx = make_transaction(db, user, food, "30000")
    refund = _refund(db, tx, user, "10000")
    with pytest.raises(transaction_refund_service.RefundNotAllowedError, match="원래 지출을 따라가요"):
        transaction_service.update_transaction(db, refund.id, category_id=rent.id)
    db.rollback()
    # 지금 값을 그대로 보내는 수정 화면은 통과한다
    assert transaction_service.update_transaction(
        db, refund.id, category_id=food.id, owner_user_id=None, description="부분 환불"
    ).description == "부분 환불"
    # 원 거래를 지워 연결이 풀린 환불은 자유롭게 고친다
    transaction_service.delete_transaction(db, tx.id)
    assert transaction_service.update_transaction(db, refund.id, category_id=rent.id).category_id == rent.id


def test_restoring_refund(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "20000").id
    make_transaction(db, user, food, "1000")  # SQLite가 지운 id를 다시 쓰지 않게
    transaction_service.delete_transaction(db, refund_id)

    replacement = _refund(db, tx, user, "15000")
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError):  # 두 번 돌려받은 셈이 된다
        transaction_trash_service.restore_deleted(db, refund_id)
    db.rollback()
    transaction_service.delete_transaction(db, replacement.id)
    restored, warnings = transaction_trash_service.restore_deleted(db, refund_id)
    assert (restored.amount, restored.refund_of_id, warnings) == (Decimal("-20000"), tx.id, [])

    transaction_service.delete_transaction(db, refund_id)
    transaction_service.delete_transaction(db, tx.id)
    restored, warnings = transaction_trash_service.restore_deleted(db, refund_id)
    assert restored.refund_of_id is None
    assert len(warnings) == 1


def test_refund_is_not_learned_or_suggested_as_frequent(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", description="마트")
    _refund(db, tx, user, "30000")
    assert [t.id for t in transaction_service.frequent_unique_transactions(db, "expense", AUG31)] == [tx.id]
    index = transaction_import_inference.build_memo_index(db)
    assert index.exact("expense", "마트")[food.id][0] == 1


def test_small_frequent_rule_ignores_refunds():
    meta = {1: CategoryMeta(id=1, name="카페", type="variable", is_discretionary=True)}
    rows = [TxRow("2026-08", "expense", 1, Decimal(a)) for a in ("5000", "5000", "-5000")]
    assert small_frequent_opportunities(rows, meta, Decimal("10000"), 3, 30) == []
    [found] = small_frequent_opportunities(rows, meta, Decimal("10000"), 2, 30)
    assert found.current_monthly_amount == 10000


def test_daily_summary_reports_refund_separately(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    make_user(db)
    tx = make_transaction(db, user, food, "30000", description="마트")
    refund = _refund(db, tx, user, "10000")
    tx.created_at = refund.created_at = datetime(2026, 8, 10, 12)
    db.commit()

    def summaries(day):
        notification_inbox_service.log_partner_daily_spending(db, today=day, now=datetime(2026, 8, 12, 21))
        return [n.detail for n in db.query(NotificationLog).filter_by(notif_type="partner_daily_spending")]

    [detail] = summaries(date(2026, 8, 10))
    assert "지출 1건, 30,000원" in detail
    assert "환불 10,000원" in detail
    refund.created_at = datetime(2026, 8, 11, 12)  # 환불만 있는 날은 남기지 않는다
    db.commit()
    assert len(summaries(date(2026, 8, 11))) == 1


def test_net_negative_category_does_not_break_reports(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", date(2026, 7, 31))
    _refund(db, tx, user, "30000")  # 8월은 환불만 있다
    breakdown = transaction_report_service.category_breakdown(db, AUG1, AUG31, "expense")
    assert breakdown[0]["amount"] == -30000
    assert transaction_report_service.top_overspend_categories(breakdown, {food.id: Decimal("-50000")}) == []
    bars = email_templates._category_bars(breakdown)
    assert "width=\"-" not in bars and "height:6px" not in bars  # 환불뿐인 카테고리는 막대 없이
    type_bar = email_templates._type_breakdown_bar(Decimal("1000"), Decimal("-500"), Decimal("0"))
    assert 'width="100%" style="background-color' in type_bar  # 음수 칸이 분모를 줄여 폭이 넘치지 않게
    assert budget_service.budget_vs_actual(db, "2026-08") is not None


def test_expense_project_total_is_reduced(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.models.expense_project import ExpenseProject, ExpenseProjectItem

    project = ExpenseProject(name="결혼", items=[ExpenseProjectItem(name="식장", budget_amount=Decimal("0"))])
    db.add(project)
    db.commit()
    tx = make_transaction(db, user, food, "30000", expense_project_item_id=project.items[0].id)
    _refund(db, tx, user, "10000")
    out = expense_project_service.detail(db, project.id)
    assert (out["total_spent"], out["transaction_count"]) == (20000, 1)  # 환불은 따로 한 건으로 세지 않는다


def test_assigning_original_moves_its_refunds(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    from app.models.expense_project import ExpenseProject, ExpenseProjectItem

    project = ExpenseProject(
        name="결혼",
        items=[ExpenseProjectItem(name="식장", budget_amount=Decimal("0")),
               ExpenseProjectItem(name="스드메", budget_amount=Decimal("0"))],
    )
    db.add(project)
    db.commit()
    a, b = project.items
    tx = make_transaction(db, user, food, "100000", expense_project_item_id=a.id)
    follows, kept = _refund(db, tx, user, "40000"), _refund(db, tx, user, "1000")
    kept.expense_project_item_id = None  # 이 규칙 전에 따로 풀어 둔 환불은 그대로
    db.commit()

    with pytest.raises(transaction_refund_service.RefundNotAllowedError):  # 환불만 다른 항목으로는 못 옮긴다
        expense_project_service.assign_transactions(db, [follows.id], b.id)
    db.rollback()
    assert expense_project_service.assign_transactions(db, [tx.id], b.id) == 1

    db.expire_all()
    assert (follows.expense_project_item_id, kept.expense_project_item_id) == (b.id, None)
    spent = {i["name"]: i["spent"] for i in expense_project_service.detail(db, project.id)["items"]}
    assert spent == {"식장": 0, "스드메": 60000}
    # 원 거래와 함께 고르면 환불도 같은 곳으로 간다
    assert expense_project_service.assign_transactions(db, [tx.id, follows.id], None) == 2


def test_csv_round_trip_is_idempotent_and_keeps_refund_apart(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", date(2026, 8, 10), description="마트")
    _refund(db, tx, user, "30000")
    text = transaction_import_service.export_csv(transaction_service.list_transactions(db, AUG1, AUG31))
    assert "환불,식비,30000.00,마트" in text

    again = transaction_import_service.import_csv(db, text, user.id)
    assert (again["created"], len(again["skipped"])) == (0, 2)

    db.query(Transaction).delete()
    db.commit()
    assert transaction_import_service.import_csv(db, text, user.id)["created"] == 2  # 같은 날·메모여도 합치지 않는다
    assert sorted(t.amount for t in db.query(Transaction)) == [Decimal("-30000"), Decimal("30000")]


def test_csv_rejects_zero_savings_and_bare_negative_refunds(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    _saving_category(db)
    result = transaction_import_service.import_csv(
        db,
        "날짜,구분,카테고리,금액,메모\n2026-08-10,환불,식비,0,a\n2026-08-10,환불,저축,100,b\n2026-08-10,지출,식비,-100,c\n",
        user.id,
    )
    assert (result["created"], len(result["skipped"])) == (0, 3)


def test_refund_date_cannot_be_before_original(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", date(2026, 8, 10))
    with pytest.raises(transaction_refund_service.InvalidRefundDateError, match="2026-08-10"):
        _refund(db, tx, user, "1000", day=date(2026, 8, 9))
    refund = _refund(db, tx, user, "1000", day=date(2026, 8, 10))  # 같은 날 취소는 된다
    with pytest.raises(transaction_refund_service.InvalidRefundDateError):
        transaction_service.update_transaction(db, refund.id, transaction_date=date(2026, 8, 1))
    db.rollback()
    # 원 거래를 지워 연결이 풀린 환불은 날짜도 자유롭게 고친다
    transaction_service.delete_transaction(db, tx.id)
    assert transaction_service.update_transaction(
        db, refund.id, transaction_date=date(2026, 8, 1)
    ).transaction_date == date(2026, 8, 1)


@pytest.mark.parametrize("restore_refund_first", [False, True])
@pytest.mark.parametrize("delete_refund_first", [False, True])
def test_refund_relinks_whatever_order_it_is_deleted_and_restored(seeded_db, delete_refund_first, restore_refund_first):
    """원 거래와 환불을 둘 다 지웠다 되살려도 어떤 순서든 다시 이어진다 — 안 이어지면 같은 지출을 또 환불할 수 있다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "20000").id
    make_transaction(db, user, food, "1000")  # SQLite가 지운 id를 다시 쓰지 않게
    for tx_id in ([refund_id, tx.id] if delete_refund_first else [tx.id, refund_id]):
        transaction_service.delete_transaction(db, tx_id)

    for tx_id in ([refund_id, tx.id] if restore_refund_first else [tx.id, refund_id]):
        transaction_trash_service.restore_deleted(db, tx_id)
    db.commit()

    db.expire_all()
    assert db.get(Transaction, refund_id).refund_of_id == tx.id
    assert db.get(Transaction, tx.id).refunded_amount == 20000
    with pytest.raises(transaction_refund_service.RefundExceedsOriginalError):
        _refund(db, db.get(Transaction, tx.id), user, "10001")


def test_restoring_refund_before_its_original_says_it_will_relink(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "20000").id
    make_transaction(db, user, food, "1000")
    transaction_service.delete_transaction(db, refund_id)  # 환불 스냅샷에 원 거래 연결이 남는 순서
    transaction_service.delete_transaction(db, tx.id)

    _, warnings = transaction_trash_service.restore_deleted(db, refund_id)

    assert warnings == ["원래 지출도 지워져 있어요. 그 지출을 되돌리면 이 환불이 다시 이어져요."]


def test_relinked_refund_follows_fields_cleared_on_restore(seeded_db):
    """원 거래를 되살리며 비활성 카드를 비우면 다시 이은 환불도 비운다 — 안 그러면 이후 원 거래를 고쳐도 따라가지 않는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("0"))
    card = card_service.create_card(db, "내 카드", "credit", account.id, owner_user_id=user.id)
    other = card_service.create_card(db, "새 카드", "debit", account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", card_id=card.id)
    refund = _refund(db, tx, user, "10000")
    make_transaction(db, user, food, "1000")
    transaction_service.delete_transaction(db, tx.id)
    card_service.deactivate_card(db, card.id)

    restored, _ = transaction_trash_service.restore_deleted(db, tx.id)
    db.commit()

    db.expire_all()
    assert (restored.card_id, refund.card_id, refund.account_id) == (None, None, account.id)
    transaction_service.update_transaction(db, tx.id, card_id=other.id)
    db.expire_all()
    assert refund.card_id == other.id


def test_import_undo_deletes_linked_refunds_but_keeps_them_restorable(seeded_db):
    """가져온 거래를 되돌리면 그 거래의 환불도 지운다 — 남기면 원 거래 없이 지출만 줄이고, 같은 파일을 다시 올리면
    같은 지출을 또 환불할 수 있다. 손으로 적은 환불이라 지운 거래 목록에 남긴다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    imported = transaction_import_service.import_csv(db, "날짜,구분,카테고리,금액,메모\n2026-08-10,지출,식비,30000,마트\n", user.id)
    tx_id = imported["created_ids"][0]
    refund = _refund(db, db.get(Transaction, tx_id), user, "10000")
    kept = make_transaction(db, user, food, "5000")

    result = transaction_service.bulk_delete_transactions(db, [tx_id], keep_snapshots=False)

    assert result == (1, [], 1)
    assert db.query(Transaction).all() == [kept]
    assert [r.id for r in transaction_trash_service.list_deleted(db, now=datetime(2026, 8, 11))] == [refund.id]
    _, warnings = transaction_trash_service.restore_deleted(db, refund.id, now=datetime(2026, 8, 11))
    assert warnings == ["원래 지출이 없어져서 연결 없이 환불만 되돌렸어요."]


def test_csv_backfill_fills_refunds_with_their_original(seeded_db):
    """칸을 채운 CSV를 다시 올리면 원 거래와 같이 비어 있던 연결된 환불도 채운다. 연결된 환불 행 자체는 원 거래를
    따르므로 CSV로 채우지 않는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("0"))
    card_service.create_card(db, "내 카드", "credit", account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", date(2026, 8, 10), description="마트")
    refund = _refund(db, tx, user, "10000", day=date(2026, 8, 12))
    text = (
        "날짜,구분,카테고리,금액,메모,카드\n"
        "2026-08-10,지출,식비,30000,마트,내 카드\n"
        "2026-08-12,환불,식비,10000,마트,\n"
    )

    result = transaction_import_service.import_csv(db, text, user.id)

    assert result["created"] == 0
    db.expire_all()
    assert tx.card_id is not None
    assert (refund.card_id, refund.account_id, refund.payment_method) == (tx.card_id, account.id, "credit_card")


@pytest.mark.parametrize("change", ["income", "savings"])
def test_restoring_refund_after_original_stopped_taking_refunds_restores_unlinked(seeded_db, change):
    """원 거래가 그 사이 수입·저축이 됐으면 잇지 않는다 — 이으면 수입·저축에 음수 환불이 달린다."""
    db, user, food, salary = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["salary"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "10000").id
    transaction_service.delete_transaction(db, refund_id)
    fields = (
        {"type": "income", "category_id": salary.id}
        if change == "income"
        else {"category_id": _saving_category(db).id}
    )
    transaction_service.update_transaction(db, tx.id, **fields)

    restored, warnings = transaction_trash_service.restore_deleted(db, refund_id)

    assert (restored.refund_of_id, restored.category_id, restored.amount) == (None, food.id, Decimal("-10000"))
    assert len(warnings) == 1 and "다시 잇지 못했어요" in warnings[0]


def test_restoring_refund_dated_before_moved_original_restores_unlinked(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "10000", day=date(2026, 8, 10)).id
    transaction_service.delete_transaction(db, refund_id)
    transaction_service.update_transaction(db, tx.id, transaction_date=date(2026, 8, 20))

    restored, warnings = transaction_trash_service.restore_deleted(db, refund_id)

    assert restored.refund_of_id is None
    assert len(warnings) == 1 and "다시 잇지 못했어요" in warnings[0]


def test_restoring_original_skips_refund_moved_before_it(seeded_db):
    """연결이 빈 사이 환불 날짜를 원 거래보다 앞으로 고쳤으면 다시 잇지 않는다 — 이으면 환불이 쓰기 전 날(달)의 지출을
    줄이고, 원 거래 날짜를 고칠 때 엉뚱한 400이 난다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", date(2026, 8, 10))
    refund = _refund(db, tx, user, "10000", day=date(2026, 8, 15))
    make_transaction(db, user, food, "1000")
    transaction_service.delete_transaction(db, tx.id)
    transaction_service.update_transaction(db, refund.id, transaction_date=date(2026, 7, 28))

    restored, warnings = transaction_trash_service.restore_deleted(db, tx.id)

    db.expire_all()
    assert db.get(Transaction, refund.id).refund_of_id is None
    assert restored.refunded_amount == 0
    assert warnings == ["환불 1건은 원래 지출과 다시 잇지 못했어요."]


def test_restore_locks_related_snapshots_in_id_order_first(seeded_db):
    """원 거래와 환불을 동시에 되살리면 서로 자기 스냅샷을 잡고 상대 스냅샷을 고치러 가 교착된다 — 되살리기 전에
    관련 스냅샷을 id 순으로 한꺼번에 잠근다. 상대 스냅샷을 고칠 때도 잠근 뒤 읽는다(동시 복원이 `refund_ids`를 덮어쓰지 않게)."""
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql

    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000")
    refund_id = _refund(db, tx, user, "20000").id
    make_transaction(db, user, food, "1000")
    transaction_service.delete_transaction(db, refund_id)
    transaction_service.delete_transaction(db, tx.id)
    locks: list[str] = []

    def _record(conn, clauseelement, *_args):
        if getattr(clauseelement, "_for_update_arg", None) is not None:
            sql = clauseelement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
            locks.append(str(sql))

    engine = db.get_bind()
    event.listen(engine, "before_execute", _record)
    try:
        transaction_trash_service.restore_deleted(db, refund_id)
    finally:
        event.remove(engine, "before_execute", _record)

    snapshot_locks = [sql for sql in locks if "deleted_transactions" in sql]
    assert snapshot_locks, locks
    assert f"IN ({tx.id}, {refund_id})" in snapshot_locks[0]  # 둘 다, 작은 id부터
    assert all("FOR UPDATE" in sql for sql in snapshot_locks)


def test_restoring_refund_follows_original_current_fields(seeded_db):
    """지운 사이 원 거래의 카테고리·카드를 바꿨으면 되살린 환불도 지금 값을 따른다(옛 카테고리에 마이너스가 남지 않게).
    원 거래의 카드가 비활성이어도 환불을 만들 때처럼 그대로 쓴다."""
    db, user, food, events = seeded_db["db"], seeded_db["user"], seeded_db["food"], seeded_db["events"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("100000"))
    old_card = card_service.create_card(db, "옛 카드", "credit", account.id, owner_user_id=user.id)
    new_card = card_service.create_card(db, "새 카드", "debit", account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", card_id=old_card.id)
    refund_id = _refund(db, tx, user, "10000").id
    transaction_service.delete_transaction(db, refund_id)
    transaction_service.update_transaction(db, tx.id, category_id=events.id, card_id=new_card.id)
    card_service.deactivate_card(db, new_card.id)

    restored, warnings = transaction_trash_service.restore_deleted(db, refund_id)

    assert (restored.refund_of_id, restored.category_id, restored.card_id) == (tx.id, events.id, new_card.id)
    assert (restored.account_id, restored.payment_method, warnings) == (account.id, "debit_card", [])


def test_original_date_cannot_move_after_its_refunds(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    tx = make_transaction(db, user, food, "30000", date(2026, 8, 1))
    _refund(db, tx, user, "1000", day=date(2026, 8, 12))
    _refund(db, tx, user, "1000", day=date(2026, 8, 10))
    with pytest.raises(transaction_refund_service.InvalidRefundDateError, match="2026-08-10"):
        transaction_service.update_transaction(db, tx.id, transaction_date=date(2026, 8, 11))
    db.rollback()
    moved = transaction_service.update_transaction(db, tx.id, transaction_date=date(2026, 8, 10))  # 같은 날까지는 된다
    assert moved.transaction_date == date(2026, 8, 10)


def test_follow_original_moves_only_refunds_with_the_old_value(seeded_db):
    db, user, food, events, rent = (seeded_db[k] for k in ("db", "user", "food", "events", "rent"))
    tx = make_transaction(db, user, food, "30000")
    same, other = _refund(db, tx, user, "1000"), _refund(db, tx, user, "2000")
    other.category_id = rent.id
    db.commit()

    transaction_refund_service.follow_original(db, tx.id, "category_id", food.id, events.id)
    transaction_refund_service.follow_original(db, tx.id, "category_id", events.id, events.id)  # 같으면 아무것도 안 함
    db.commit()

    db.expire_all()
    assert (same.category_id, other.category_id, tx.category_id) == (events.id, rent.id, food.id)


def test_ensure_follows_original_allows_current_or_original_value_only(seeded_db):
    db, user, food, events, rent = (seeded_db[k] for k in ("db", "user", "food", "events", "rent"))
    tx = make_transaction(db, user, food, "30000")
    refund = _refund(db, tx, user, "1000")
    refund.category_id = rent.id  # 규칙 전에 따로 바꿔 둔 환불
    check = transaction_refund_service.ensure_follows_original

    check(refund, tx, {"category_id": rent.id, "description": "메모만"})  # 지금 값 그대로
    check(refund, tx, {"category_id": food.id})  # 원 거래 값으로 되돌림
    with pytest.raises(transaction_refund_service.RefundNotAllowedError):
        check(refund, tx, {"category_id": events.id})


def test_card_deduction_usage_is_never_negative(seeded_db):
    """지난해 카드로 쓴 것을 올해 환불하면 올해 누계가 음수다 — 화면에는 0으로."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = account_service.create_account(db, "생활비", "bank", Decimal("100000"))
    card = card_service.create_card(db, "내 카드", "credit", account.id, owner_user_id=user.id)
    tx = make_transaction(db, user, food, "30000", date(2025, 12, 20), card_id=card.id)
    _refund(db, tx, user, "30000", day=date(2026, 1, 5))

    usage = card_deduction_service.build(db, 2026, date(2026, 12, 3))["people"][0]["usage"]

    assert (usage["credit"], usage["debit"], usage["cash"], usage["excluded_total"]) == (0, 0, 0, 0)


def test_refund_does_not_carry_foreign_amount(seeded_db):
    """환불은 원 거래의 외화를 따라가지 않는다 — 돌려받은 원화만 적는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    original = make_transaction(db, user, food, "30000", foreign_currency="JPY", foreign_amount=Decimal("3300"))

    refund = transaction_refund_service.create_refund(
        db, original.id, user_id=user.id, amount=Decimal("10000"), transaction_date=original.transaction_date
    )

    assert (refund.foreign_currency, refund.foreign_amount) == (None, None)
