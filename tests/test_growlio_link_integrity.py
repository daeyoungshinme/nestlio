"""growlio 연결 정합성 — 같은 계좌의 중복 연결, 출금 반영 계좌, 비활성 항목에 새 거래."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.growlio_push_queue import GrowlioPushQueue
from app.models.savings_product import SavingsProduct
from app.models.user import User
from app.services import (
    account_service,
    card_service,
    growlio_client,
    growlio_push_service,
    savings_product_growlio_service,
    savings_product_service,
    transaction_service,
)
from app.services.transaction_service import InvalidTransactionReferenceError

NOW = datetime(2026, 11, 19, 9, 0)


def test_account_import_with_duplicate_ids_creates_one(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with patch(
        "app.services.account_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "g-1", "name": "국민은행", "asset_type": "BANK_ACCOUNT", "current_value_krw": 1.0}],
    ):
        created = account_service.import_from_growlio(db, ["g-1", "g-1"], "token", user.id)
    assert len(created) == 1
    assert db.query(Account).filter(Account.growlio_account_id == "g-1").count() == 1


def test_product_import_with_duplicate_ids_creates_one(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    with patch(
        "app.services.savings_product_growlio_service.growlio_client.fetch_account_balances",
        return_value=[{"id": "g-2", "name": "ETF", "asset_type": "STOCK_KIWOOM", "current_value_krw": 1000.0}],
    ):
        created = savings_product_growlio_service.import_from_growlio(db, ["g-2", "g-2"], "token", user.id, now=NOW)
    assert len(created) == 1


def test_concurrent_duplicate_link_is_conflict_not_500(seeded_db):
    """사전 검사를 둘 다 통과한 동시 요청 — 활성 연결 유니크 인덱스가 막고 409로 바뀐다."""
    db = seeded_db["db"]
    db.add(SavingsProduct(name="A", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"), growlio_account_id="g-3"))
    db.commit()
    db.add(SavingsProduct(name="B", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"), growlio_account_id="g-3"))
    with pytest.raises(growlio_client.GrowlioAccountAlreadyLinkedError):
        growlio_client.commit_growlio_links(db)
    assert db.query(SavingsProduct).count() == 1


def test_inactive_rows_may_share_a_growlio_account(seeded_db):
    db = seeded_db["db"]
    db.add_all(
        [
            Account(name="옛", account_type="bank", initial_balance=Decimal("0"), growlio_account_id="g-4", is_active=False),
            Account(name="새", account_type="bank", initial_balance=Decimal("0"), growlio_account_id="g-4"),
        ]
    )
    growlio_client.commit_growlio_links(db)
    assert db.query(Account).count() == 2


def _savings(db, growlio_account_id="g-5"):
    category = Category(name="저축/투자", type="fixed", color="#10b981", is_savings=True, sort_order=0)
    product = SavingsProduct(
        name="ETF", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"), growlio_account_id=growlio_account_id
    )
    db.add_all([category, product])
    db.commit()
    return category, product


def _deposit(db, user, category, product):
    return transaction_service.create_transaction(
        db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal("300000"),
        transaction_date=date(2026, 11, 1), savings_product_id=product.id,
    )


def test_withdrawal_goes_to_the_account_the_deposit_was_sent_to(seeded_db):
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    tx = _deposit(db, user, category, product)
    savings_product_service.set_growlio_link(db, product.id, "g-6", auto_sync_enabled=True)

    transaction_service.delete_transaction(db, tx.id)

    rows = db.query(GrowlioPushQueue).order_by(GrowlioPushQueue.id).all()
    assert [(r.transaction_type, r.growlio_account_id) for r in rows] == [("DEPOSIT", "g-5"), ("WITHDRAWAL", "g-5")]


def test_withdrawal_without_queue_record_uses_current_link(seeded_db):
    """아웃박스 이전에 직접 보낸 입금은 큐 기록이 없다 — 지금 연동된 계좌에서 뺀다(기존 동작)."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    tx = _deposit(db, user, category, product)
    db.query(GrowlioPushQueue).delete()
    tx.created_at = growlio_push_service.OUTBOX_STARTED_AT - timedelta(days=1)
    db.commit()

    transaction_service.delete_transaction(db, tx.id)

    rows = db.query(GrowlioPushQueue).all()
    assert [(r.transaction_type, r.growlio_account_id) for r in rows] == [("WITHDRAWAL", "g-5")]


def test_no_withdrawal_for_deposit_made_while_unlinked(seeded_db):
    """미연동 상품에 기록한 거래(큐 행 없음)는 growlio에 간 적이 없다 — 나중에 연동한 뒤 지워도 그 계좌에서 빼지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db, growlio_account_id=None)
    tx = _deposit(db, user, category, product)
    assert db.query(GrowlioPushQueue).count() == 0
    savings_product_service.set_growlio_link(db, product.id, "g-7", auto_sync_enabled=True)

    transaction_service.delete_transaction(db, tx.id)

    assert db.query(GrowlioPushQueue).count() == 0


def test_no_withdrawal_for_abandoned_deposit_and_it_leaves_failed_list(seeded_db):
    """보내기를 포기한 입금은 growlio에 없다 — 거래를 지우면 출금 대신 그 입금 행을 지워 실패 배너에서도 사라진다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    tx = _deposit(db, user, category, product)
    deposit = db.query(GrowlioPushQueue).one()
    deposit.attempts = growlio_push_service.MAX_ATTEMPTS
    db.commit()

    transaction_service.delete_transaction(db, tx.id)

    assert db.query(GrowlioPushQueue).count() == 0


def test_pending_deposit_still_gets_withdrawal(seeded_db):
    """아직 재전송 중인(포기 안 한) 입금은 곧 growlio에 갈 수 있어(응답만 잃었을 수도) 지우지 않고 출금을 뒤에 쌓는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    tx = _deposit(db, user, category, product)
    db.query(GrowlioPushQueue).one().attempts = 1
    db.commit()

    transaction_service.delete_transaction(db, tx.id)

    assert [r.transaction_type for r in db.query(GrowlioPushQueue).order_by(GrowlioPushQueue.id)] == ["DEPOSIT", "WITHDRAWAL"]


def _server_error():
    return growlio_client.GrowlioRequestError("growlio API 오류 (status=500)", upstream_status=500)


def _flush(db, user_id):
    with patch("app.database.SessionLocal", return_value=db), patch.object(db, "close"):
        return growlio_push_service.flush_pending("token", user_id, now=datetime(2026, 11, 2))


def test_withdrawal_is_not_sent_before_its_pending_deposit(seeded_db):
    """입금이 5xx로 대기 중일 때 거래를 지우면 출금이 먼저 growlio에 가면 안 된다 — 입금을 끝내 포기하면 고아 출금이
    남는다. 재전송도 입금 → 출금 순으로만 보낸다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    with patch.object(growlio_client, "push_transaction", side_effect=_server_error()):
        tx = transaction_service.create_transaction(
            db, user_id=user.id, category_id=category.id, type_="expense", amount=Decimal("300000"),
            transaction_date=date(2026, 11, 1), savings_product_id=product.id, bearer_token="token",
        )
    with patch.object(growlio_client, "push_transaction") as push:
        transaction_service.delete_transaction(db, tx.id, bearer_token="token", caller_id=user.id)
    push.assert_not_called()

    with patch.object(growlio_client, "push_transaction", side_effect=_server_error()) as push:
        assert _flush(db, user.id) == 0
    assert push.call_count == 1  # 입금만 시도, 출금은 기다린다

    with patch.object(growlio_client, "push_transaction") as push:
        assert _flush(db, user.id) == 2
    assert [c.args[2] for c in push.call_args_list] == ["DEPOSIT", "WITHDRAWAL"]


def test_abandoning_deposit_drops_its_waiting_withdrawal(seeded_db):
    """기다리던 출금 앞의 입금을 포기하면 growlio엔 둘 다 간 적이 없다 — 쌍으로 지워 실패 배너에도 남기지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    tx = _deposit(db, user, category, product)
    deposit = db.query(GrowlioPushQueue).one()
    deposit.server_errors = growlio_push_service.MAX_SERVER_ERRORS - 1
    db.commit()
    transaction_service.delete_transaction(db, tx.id)
    assert db.query(GrowlioPushQueue).count() == 2

    with patch.object(growlio_client, "push_transaction", side_effect=_server_error()):
        _flush(db, user.id)

    assert db.query(GrowlioPushQueue).count() == 0
    assert growlio_push_service.list_failed(db, user.id) == []


def test_removed_owners_product_stages_no_push(seeded_db):
    """제거된 배우자의 growlio 계좌를 아는 토큰은 다시 오지 않는다 — 큐에 쌓아도 아무도 보내지 못한다."""
    db, user = seeded_db["db"], seeded_db["user"]
    spouse = User(email="gone@example.com", display_name="떠난 배우자", removed_at=datetime(2026, 10, 1))
    db.add(spouse)
    db.commit()
    category, product = _savings(db)
    product.owner_user_id = spouse.id
    db.commit()

    _deposit(db, user, category, product)

    assert db.query(GrowlioPushQueue).count() == 0


def test_new_transaction_rejects_inactive_product_and_account(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    category, product = _savings(db, growlio_account_id=None)
    account = Account(name="닫은 통장", account_type="bank", initial_balance=Decimal("0"), is_active=False)
    product.is_active = False
    db.add(account)
    db.commit()
    with pytest.raises(InvalidTransactionReferenceError):
        _deposit(db, user, category, product)
    with pytest.raises(InvalidTransactionReferenceError):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
            transaction_date=date(2026, 11, 1), account_id=account.id,
        )


def test_card_overrides_stale_account_before_it_is_checked(seeded_db):
    """카드가 있으면 계좌는 카드의 결제계좌로 덮인다 — 폼에 남은 낡은 비활성 계좌 id 때문에 400을 내지 않는다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    closed = Account(name="닫은 통장", account_type="bank", initial_balance=Decimal("0"), is_active=False)
    paying = Account(name="결제 통장", account_type="bank", initial_balance=Decimal("0"))
    db.add_all([closed, paying])
    db.commit()
    card = card_service.create_card(db, "신한", "credit", paying.id)

    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 11, 1), account_id=closed.id, card_id=card.id,
    )
    assert tx.account_id == paying.id

    plain = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 11, 1),
    )
    updated = transaction_service.update_transaction(db, plain.id, account_id=closed.id, card_id=card.id)
    assert updated.account_id == paying.id


def test_editing_old_transaction_keeps_inactive_account(seeded_db):
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    account = Account(name="통장", account_type="bank", initial_balance=Decimal("0"))
    db.add(account)
    db.commit()
    tx = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 11, 1), account_id=account.id,
    )
    account.is_active = False
    db.commit()

    updated = transaction_service.update_transaction(db, tx.id, description="메모", account_id=account.id)
    assert updated.description == "메모"


def test_removed_spouse_cannot_be_newly_assigned_as_owner(seeded_db):
    """제거된 배우자를 새 거래의 소유자로 지정하면 400 — 그 전에 그 사람 소유였던 거래는 그대로 고칠 수 있다."""
    db, user, food = seeded_db["db"], seeded_db["user"], seeded_db["food"]
    spouse = User(email="spouse2@example.com", display_name="Spouse 2")
    db.add(spouse)
    db.commit()
    old = transaction_service.create_transaction(
        db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
        transaction_date=date(2026, 11, 1), owner_user_id=spouse.id,
    )
    spouse.removed_at = datetime(2026, 11, 2)
    db.commit()

    with pytest.raises(InvalidTransactionReferenceError):
        transaction_service.create_transaction(
            db, user_id=user.id, category_id=food.id, type_="expense", amount=Decimal("1000"),
            transaction_date=date(2026, 11, 3), owner_user_id=spouse.id,
        )
    updated = transaction_service.update_transaction(db, old.id, amount=Decimal("2000"))
    assert updated.owner_user_id == spouse.id
    # 공통으로 바꾼 뒤 다시 제거된 배우자로 되돌리는 것은 "새로" 지정이라 막힌다
    transaction_service.update_transaction(db, old.id, owner_user_id=None)
    with pytest.raises(InvalidTransactionReferenceError):
        transaction_service.update_transaction(db, old.id, owner_user_id=spouse.id)


def test_no_withdrawal_after_withdrawal_from_a_later_linked_account(seeded_db):
    """연동 상품 → 미연동 상품으로 옮긴 거래(입금 되돌림, 새 입금 없음)는 그 뒤 상품을 연동해도 growlio에 남은 입금이
    없다 — 지우거나 고쳐도 새로 연동한 계좌에서 빼지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, linked = _savings(db)
    unlinked = SavingsProduct(name="적금", current_balance=Decimal("0"), monthly_saving_amount=Decimal("0"))
    db.add(unlinked)
    db.commit()
    tx = _deposit(db, user, category, linked)
    transaction_service.update_transaction(db, tx.id, savings_product_id=unlinked.id)
    savings_product_service.set_growlio_link(db, unlinked.id, "g-later", auto_sync_enabled=True)

    transaction_service.update_transaction(db, tx.id, amount=Decimal("100000"))
    transaction_service.delete_transaction(db, tx.id)

    rows = db.query(GrowlioPushQueue).order_by(GrowlioPushQueue.id).all()
    assert [(r.transaction_type, r.growlio_account_id) for r in rows] == [
        ("DEPOSIT", "g-5"),
        ("WITHDRAWAL", "g-5"),
        ("DEPOSIT", "g-later"),  # 수정 때의 새 입금은 연동된 지금 계좌로
        ("WITHDRAWAL", "g-later"),  # 그 입금을 되돌리는 출금만
    ]


def test_bulk_delete_keeps_sending_after_a_withdrawal_waiting_for_its_deposit(seeded_db):
    """앞 거래의 출금이 대기 중인 입금을 기다려도 growlio가 내려간 게 아니다 — 다음 거래의 출금은 바로 보낸다."""
    db, user = seeded_db["db"], seeded_db["user"]
    category, product = _savings(db)
    waiting = _deposit(db, user, category, product)  # 입금 미전송(토큰 없이 만듦)
    sent = _deposit(db, user, category, product)
    db.query(GrowlioPushQueue).filter(GrowlioPushQueue.transaction_id == sent.id).one().sent_at = NOW
    db.commit()

    with patch.object(growlio_client, "push_transaction") as push:
        transaction_service.bulk_delete_transactions(db, [waiting.id, sent.id], bearer_token="token", caller_id=user.id)

    assert [(c.args[2], c.kwargs["external_ref"]) for c in push.call_args_list] == [
        ("WITHDRAWAL", growlio_push_service.external_ref(
            db.query(GrowlioPushQueue).filter(
                GrowlioPushQueue.transaction_id == sent.id, GrowlioPushQueue.transaction_type == "WITHDRAWAL"
            ).one()
        )),
    ]
