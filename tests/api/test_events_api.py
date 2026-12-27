from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from tests.factories import make_user


def test_create_list_update_delete_event(client, seeded_db):
    create_resp = client.post(
        "/api/v1/events",
        json={
            "title": "병원",
            "start_at": "2026-07-15T10:00:00",
            "frequency": "once",
        },
    )
    assert create_resp.status_code == 201
    event_id = create_resp.json()["id"]
    assert create_resp.json()["creator"]["id"] == str(seeded_db["user"].id)

    list_resp = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})
    assert list_resp.status_code == 200
    assert any(item["id"] == event_id for item in list_resp.json()["items"])

    update_resp = client.put(
        f"/api/v1/events/{event_id}",
        json={
            "title": "병원 (변경)",
            "start_at": "2026-07-16T11:00:00",
            "frequency": "once",
        },
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["title"] == "병원 (변경)"

    delete_resp = client.delete(f"/api/v1/events/{event_id}")
    assert delete_resp.status_code == 204

    list_resp2 = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})
    assert all(item["id"] != event_id for item in list_resp2.json()["items"])


def test_create_event_normalizes_start_to_kst_wall_clock_without_fraction(client):
    """오프셋이 붙은 시각은 KST 벽시계로 옮기고 초 미만은 버린다 — 리마인더 dedup 키(isoformat)가
    NotificationLog.year_month String(20)을 넘으면 리마인더 기록이 매번 실패한다."""
    resp = client.post(
        "/api/v1/events",
        json={"title": "병원", "start_at": "2026-07-15T01:00:00.123456+00:00", "end_at": "2026-07-15T11:30:00.5"},
    )
    assert resp.status_code == 201
    assert resp.json()["start_at"] == "2026-07-15T10:00:00"
    assert resp.json()["end_at"] == "2026-07-15T11:30:00"


def test_update_missing_event_returns_404(client):
    resp = client.put(
        "/api/v1/events/999999",
        json={"title": "없음", "start_at": "2026-07-16T11:00:00", "frequency": "once"},
    )
    assert resp.status_code == 404


def test_delete_missing_event_returns_404(client):
    resp = client.delete("/api/v1/events/999999")
    assert resp.status_code == 404


def test_list_events_includes_recurring_due_in_range(client, seeded_db):
    db, user, rent = seeded_db["db"], seeded_db["user"], seeded_db["rent"]
    from app.services import recurring_service

    recurring_service.create_recurring(
        db, name="월세", category_id=rent.id, amount=Decimal("800000"),
        frequency="monthly", start_date=date(2026, 7, 5), created_by=user.id,
    )

    resp = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["recurring_due"]) == 1
    assert body["recurring_due"][0]["name"] == "월세"
    assert body["recurring_due"][0]["next_due_date"] == "2026-07-05"
    assert body["recurring_occurrences"] == [{"recurring_id": body["recurring_due"][0]["id"], "date": "2026-07-05"}]

    # 다음 달 캘린더에도 그 달 회차가 보인다(다음 기한은 아직 7월)
    august = client.get("/api/v1/events", params={"date_from": "2026-08-01", "date_to": "2026-08-31"}).json()
    assert [r["next_due_date"] for r in august["recurring_due"]] == ["2026-07-05"]
    assert [o["date"] for o in august["recurring_occurrences"]] == ["2026-08-05"]


def test_create_event_with_assignee_and_complete_toggle(client, seeded_db):
    user = seeded_db["user"]
    create_resp = client.post(
        "/api/v1/events",
        json={
            "title": "장보기",
            "start_at": "2026-07-15T10:00:00",
            "frequency": "once",
            "assignee_id": str(user.id),
        },
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["assignee"]["id"] == str(user.id)
    assert body["completed_at"] is None
    event_id = body["id"]

    complete_resp = client.patch(f"/api/v1/events/{event_id}/complete", json={"completed": True})
    assert complete_resp.status_code == 200
    assert complete_resp.json()["completed_at"] is not None

    uncomplete_resp = client.patch(f"/api/v1/events/{event_id}/complete", json={"completed": False})
    assert uncomplete_resp.status_code == 200
    assert uncomplete_resp.json()["completed_at"] is None


def test_complete_missing_event_returns_404(client):
    resp = client.patch("/api/v1/events/999999/complete", json={"completed": True})
    assert resp.status_code == 404


def test_weekly_event_expands_into_multiple_occurrences(client):
    client.post(
        "/api/v1/events",
        json={
            "title": "장보기",
            "start_at": "2026-07-01T09:00:00",
            "frequency": "weekly",
        },
    )

    resp = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-31"})

    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 5


@patch("app.services.notification_service.gmail_service.send_email")
def test_event_crud_notifies_other_spouse(mock_send, client, seeded_db, gmail_connected):
    db = seeded_db["db"]
    spouse2 = make_user(db)

    event_id = client.post(
        "/api/v1/events", json={"title": "여행", "start_at": "2026-08-01T09:00:00", "frequency": "once"}
    ).json()["id"]
    assert client.delete(f"/api/v1/events/{event_id}").status_code == 204

    subjects = [c.args[0] for c in mock_send.call_args_list]
    assert subjects == ["[Nestlio] 새 일정이 등록되었습니다: 여행", "[Nestlio] 일정이 삭제되었습니다: 여행"]
    assert all(c.kwargs["to"] == [spouse2.email] for c in mock_send.call_args_list)


def test_complete_recurring_occurrence_via_api(client):
    event_id = client.post(
        "/api/v1/events", json={"title": "장보기", "start_at": "2026-07-01T09:00:00", "frequency": "weekly"}
    ).json()["id"]

    resp = client.patch(
        f"/api/v1/events/{event_id}/complete", json={"completed": True, "occurrence_date": "2026-07-08"}
    )
    assert resp.status_code == 200
    assert resp.json()["occurrence_start"] == "2026-07-08T09:00:00"
    assert resp.json()["completed_at"] is not None

    items = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-15"}).json()["items"]
    assert [(i["occurrence_start"][:10], i["completed_at"] is not None) for i in items] == [
        ("2026-07-01", False),
        ("2026-07-08", True),
        ("2026-07-15", False),
    ]


def test_complete_recurring_without_valid_occurrence_returns_400(client):
    event_id = client.post(
        "/api/v1/events", json={"title": "장보기", "start_at": "2026-07-01T09:00:00", "frequency": "weekly"}
    ).json()["id"]

    assert client.patch(f"/api/v1/events/{event_id}/complete", json={"completed": True}).status_code == 400
    assert (
        client.patch(
            f"/api/v1/events/{event_id}/complete", json={"completed": True, "occurrence_date": "2026-07-02"}
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "patch_fields",
    [
        {"title": "   "},
        {"end_at": "2026-07-01T08:00:00"},
        {"frequency": "weekly", "recurrence_end_date": "2026-06-30"},
        {"reminder_minutes_before": -1},
        {"reminder_minutes_before": 7 * 24 * 60 + 1},
    ],
)
def test_create_event_rejects_invalid_input(client, patch_fields):
    """전에는 빈 제목·시작보다 이른 종료·시작보다 이른 반복 종료일·범위 밖 리마인더가 그대로 저장됐다."""
    payload = {"title": "병원", "start_at": "2026-07-01T09:00:00", **patch_fields}
    assert client.post("/api/v1/events", json=payload).status_code == 422


def test_create_event_strips_title(client):
    resp = client.post("/api/v1/events", json={"title": "  병원  ", "start_at": "2026-07-01T09:00:00"})
    assert resp.status_code == 201
    assert resp.json()["title"] == "병원"


def test_gift_event_fields_round_trip_and_are_kept_when_omitted(client):
    created = client.post(
        "/api/v1/events",
        json={
            "title": "민준 결혼식",
            "start_at": "2026-07-18T12:00:00",
            "gift_person_name": "  김  민준 ",
            "gift_event_kind": "wedding",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert (body["gift_person_name"], body["gift_event_kind"]) == ("김 민준", "wedding")
    event_id = body["id"]

    listed = client.get("/api/v1/events", params={"date_from": "2026-07-01", "date_to": "2026-07-31"}).json()["items"]
    assert [(e["gift_person_name"], e["gift_event_kind"]) for e in listed if e["id"] == event_id] == [
        ("김 민준", "wedding")
    ]

    # 경조사 칸을 모르는 옛 화면의 수정은 그대로 둔다
    kept = client.put(f"/api/v1/events/{event_id}", json={"title": "결혼식", "start_at": "2026-07-18T13:00:00"})
    assert kept.json()["gift_person_name"] == "김 민준"
    # 반복으로 바꾸면서 경조사 칸을 남기면 422
    assert (
        client.put(
            f"/api/v1/events/{event_id}", json={"title": "결혼식", "start_at": "2026-07-18T13:00:00", "frequency": "weekly"}
        ).status_code
        == 422
    )
    cleared = client.put(
        f"/api/v1/events/{event_id}",
        json={"title": "결혼식", "start_at": "2026-07-18T13:00:00", "gift_person_name": None, "gift_event_kind": None},
    )
    assert (cleared.json()["gift_person_name"], cleared.json()["gift_event_kind"]) == (None, None)


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"gift_person_name": "김민준"}, "경조사 일정은 누구의 어떤 행사인지 함께 적어 주세요."),
        ({"gift_event_kind": "wedding"}, "경조사 일정은 누구의 어떤 행사인지 함께 적어 주세요."),
        (
            {"gift_person_name": "김민준", "gift_event_kind": "wedding", "frequency": "monthly"},
            "반복 일정은 경조사 일정으로 적을 수 없어요.",
        ),
    ],
)
def test_gift_event_fields_must_come_together_on_one_off_events(client, fields, message):
    resp = client.post("/api/v1/events", json={"title": "결혼식", "start_at": "2026-07-18T12:00:00", **fields})
    assert resp.status_code == 422
    assert message in resp.json()["detail"][0]["msg"]


def test_yearly_event_round_trip_and_gift_fields_rejected(client):
    res = client.post(
        "/api/v1/events",
        json={"title": "결혼기념일", "start_at": "2025-10-03T00:00:00", "all_day": True, "frequency": "yearly"},
    )
    assert res.status_code == 201
    assert res.json()["frequency"] == "yearly"

    listed = client.get("/api/v1/events", params={"date_from": "2026-10-01", "date_to": "2026-10-31"}).json()["items"]
    assert [(e["title"], e["occurrence_start"]) for e in listed] == [("결혼기념일", "2026-10-03T00:00:00")]

    gift = client.post(
        "/api/v1/events",
        json={
            "title": "결혼식",
            "start_at": "2026-10-03T12:00:00",
            "frequency": "yearly",
            "gift_person_name": "김민준",
            "gift_event_kind": "wedding",
        },
    )
    assert gift.status_code == 422
