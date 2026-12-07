"""app/exception_handlers.py — 도메인 예외(app/errors.py)의 HTTP 매핑.

라우터마다 try/except로 하던 변환을 앱 전역 한 곳으로 옮겼다. 핸들러가 빠지면 아래 오류가 전부 500이 되고,
예외 클래스의 부모를 잘못 바꾸면 상태코드가 조용히 달라지므로 기존 응답 코드를 여기서 고정한다.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.exception_handlers import register_exception_handlers
from app.services import (
    annual_plan_service,
    cashflow_plan_service,
    couple_photo_service,
    gmail_service,
    goal_service,
    google_auth,
    growlio_client,
    invite_service,
    notification_inbox_service,
    transaction_validation,
    user_service,
)


@pytest.mark.parametrize(
    ("error_cls", "expected_status"),
    [
        (growlio_client.GrowlioNotConfiguredError, 501),
        (growlio_client.GrowlioRequestError, 502),
        (growlio_client.GrowlioSyncError, 409),
        (invite_service.HouseholdFullError, 409),
        (invite_service.InviteNotFoundError, 404),
        (invite_service.InviteExpiredError, 409),
        (invite_service.InviteAlreadyAcceptedError, 409),
        (invite_service.InviteEmailMismatchError, 403),
        (notification_inbox_service.NotificationNotFoundError, 404),
        (notification_inbox_service.InvalidReactionError, 422),
        (user_service.CannotRemoveSelfError, 400),
        (goal_service.MonthlyTargetNotFoundError, 404),
        (goal_service.DuplicateFundingSourceProductError, 409),
        (goal_service.NetWorthGoalExistsError, 409),
        (annual_plan_service.PlanAlreadyExistsError, 409),
        (cashflow_plan_service.RecurringExpenseNotFoundError, 404),
        (cashflow_plan_service.AlreadyLinkedError, 409),
        (transaction_validation.InvalidSavingsLinkError, 400),
        (couple_photo_service.InvalidPhotoError, 400),
        (couple_photo_service.PhotoStorageError, 502),
        (gmail_service.GmailSendError, 502),
        (google_auth.GoogleAuthError, 409),
        (google_auth.GoogleNotConnectedError, 409),
    ],
)
def test_domain_errors_map_to_status_with_detail(error_cls, expected_status):
    app = FastAPI()
    register_exception_handlers(app)
    error = error_cls("사용자에게 보여줄 문구")

    @app.get("/boom")
    def boom():
        raise error

    resp = TestClient(app).get("/boom")
    assert resp.status_code == expected_status
    assert resp.json() == {"detail": "사용자에게 보여줄 문구"}


def test_unhandled_error_is_recorded_with_route_template_and_request_id(seeded_db):
    """처리 안 된 예외 → 500 + 요청 ID, 오류 기록은 경로 템플릿 기준, 그날 처음이면 응답 뒤 메일."""
    from unittest.mock import patch

    from app.middleware import REQUEST_ID_HEADER, register_middleware
    from app.models.error_event import ErrorEvent

    app = FastAPI()

    @app.get("/items/{item_id}")
    def broken(item_id: int):
        raise KeyError(item_id)

    register_middleware(app)
    register_exception_handlers(app)
    client = TestClient(app, raise_server_exceptions=False)

    with patch("app.services.error_event_service.send_notice_best_effort") as send:
        first = client.get("/items/1", headers={REQUEST_ID_HEADER: "abc-123"})
        client.get("/items/2")

    assert first.status_code == 500
    assert first.json() == {"detail": "서버 오류가 났어요. 잠시 뒤 다시 시도해 주세요."}
    assert first.headers[REQUEST_ID_HEADER] == "abc-123"
    db = seeded_db["db"]
    db.expire_all()
    (row,) = db.query(ErrorEvent).all()
    assert (row.source, row.error_type, row.count) == ("GET /items/{item_id}", "KeyError", 2)
    assert send.call_count == 1  # 같은 오류는 하루 한 번만
