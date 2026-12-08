from datetime import date
from decimal import Decimal

from app.services import account_service
from tests.factories import make_transaction, make_user


def test_get_settle_and_unsettle(client, seeded_db, frozen_today):
    db, me = seeded_db["db"], seeded_db["user"]
    spouse = make_user(db)
    mine = account_service.create_account(db, "내 통장", "bank", Decimal("0"), owner_user_id=me.id)
    make_transaction(db, me, seeded_db["food"], "20000", date(2026, 7, 3), account_id=mine.id)

    body = client.get("/api/v1/settlement").json()  # 기본 이번 달(2026-07)
    assert body["year_month"] == "2026-07" and body["available"] is True
    assert body["transfer"] == {"from_user_id": str(spouse.id), "to_user_id": str(me.id), "amount": "10000"}
    [item] = body["items"]
    assert item["owed_by_user_id"] == str(spouse.id) and Decimal(item["owed_amount"]) == 10000

    payload = {"year_month": "2026-07", "from_user_id": str(spouse.id), "to_user_id": str(me.id), "amount": "10000"}
    settled = client.post("/api/v1/settlement/settle", json=payload).json()["settled"]
    assert Decimal(settled["amount"]) == 10000 and settled["settled_by_user_id"] == str(me.id)

    stale = client.post("/api/v1/settlement/settle", json={**payload, "amount": "9000"})
    assert stale.status_code == 409

    resp = client.delete("/api/v1/settlement/settle", params={"year_month": "2026-07"})
    assert resp.status_code == 200 and resp.json()["settled"] is None

    assert client.get("/api/v1/settlement", params={"year_month": "2026-13"}).status_code == 422
    assert client.delete("/api/v1/settlement/settle").status_code == 422
