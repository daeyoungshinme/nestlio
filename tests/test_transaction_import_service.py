"""transaction_import_service 전용 — 흐름 전반은 test_csv_and_accounts.py, 입력 상한은 test_csv_import_validation.py,
환불 행은 test_transaction_refund_service.py가 본다. 여기는 거기서 단언하지 않던 분기."""

from app.models.transaction import Transaction
from app.services import transaction_import_service


def test_unknown_type_label_skips_only_that_row(seeded_db):
    """구분 칸이 수입/지출/환불이 아니면 그 행만 건너뛰고 이유를 알린다 — 지출로 짐작해 넣지 않는다."""
    db, user = seeded_db["db"], seeded_db["user"]
    result = transaction_import_service.import_csv(
        db, "날짜,구분,카테고리,금액,메모\n2026-08-10,이체,식비,1000,a\n2026-08-10,지출,식비,2000,b\n", user.id
    )
    assert result["created"] == 1
    assert len(result["skipped"]) == 1 and "이체" in str(result["skipped"][0])
    assert [t.description for t in db.query(Transaction)] == ["b"]
