import uuid
from unittest.mock import patch

from app.dependencies import get_token_payload


def _accept_as(client, email: str):
    """accept_invite는 body의 user_id가 아니라 검증된 JWT의 sub/email에서 신원을 가져오므로,
    "초대받은 두 번째 사용자로 로그인한 상태"를 흉내내려면 get_token_payload를 새 sub/email로
    바꿔치기해야 한다."""
    new_user_id = uuid.uuid4()
    client.app.dependency_overrides[get_token_payload] = lambda: {
        "sub": str(new_user_id),
        "email": email,
    }
    return new_user_id


def test_create_and_list_invite(client, gmail_disconnected):
    resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "spouse2@example.com"
    assert body["accepted_at"] is None
    assert "accept_url" in body
    assert body["email_sent"] is False

    resp = client.get("/api/v1/invites")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


@patch("app.services.invite_service.gmail_service.send_email")
def test_create_invite_reports_email_sent(mock_send_email, client, gmail_connected):
    resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    assert resp.status_code == 201
    assert resp.json()["email_sent"] is True
    mock_send_email.assert_called_once()


def test_household_full_returns_409(client, gmail_disconnected):
    create_resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    token = create_resp.json()["accept_url"].split("token=")[1]
    _accept_as(client, "spouse2@example.com")
    client.post(f"/api/v1/invites/token/{token}/accept", json={"display_name": "배우자"})

    resp = client.post("/api/v1/invites", json={"email": "third@example.com"})
    assert resp.status_code == 409


def test_validate_is_public_and_accept_requires_matching_jwt(client, gmail_disconnected):
    # 초대 생성은 인증된 client 픽스처로 하되, 토큰 검증은 인증 없이도 접근 가능해야 한다.
    create_resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    token = create_resp.json()["accept_url"].split("token=")[1]

    resp = client.get(f"/api/v1/invites/token/{token}")
    assert resp.status_code == 200
    assert resp.json()["email"] == "spouse2@example.com"

    new_user_id = _accept_as(client, "spouse2@example.com")
    resp = client.post(
        f"/api/v1/invites/token/{token}/accept",
        json={"display_name": "배우자"},
    )
    assert resp.status_code == 200
    assert resp.json()["id"] == str(new_user_id)
    assert resp.json()["display_name"] == "배우자"


def test_accept_invite_rejects_mismatched_email(client, gmail_disconnected):
    create_resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    token = create_resp.json()["accept_url"].split("token=")[1]

    _accept_as(client, "someone-else@example.com")
    resp = client.post(f"/api/v1/invites/token/{token}/accept", json={"display_name": "배우자"})
    assert resp.status_code == 403


def test_validate_unknown_token_returns_404(client):
    resp = client.get("/api/v1/invites/token/does-not-exist")
    assert resp.status_code == 404


def test_cancel_invite(client, gmail_disconnected):
    create_resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    invite_id = create_resp.json()["id"]

    resp = client.delete(f"/api/v1/invites/{invite_id}")
    assert resp.status_code == 204
    assert client.get("/api/v1/invites").json() == []


def test_accept_invite_with_non_uuid_sub_returns_401(client, gmail_disconnected):
    create_resp = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    token = create_resp.json()["accept_url"].split("token=")[1]
    client.app.dependency_overrides[get_token_payload] = lambda: {"sub": "not-a-uuid", "email": "spouse2@example.com"}

    resp = client.post(f"/api/v1/invites/token/{token}/accept", json={"display_name": "배우자"})
    assert resp.status_code == 401


def test_invite_email_is_normalized_and_checked(client, gmail_disconnected):
    """대소문자·앞뒤 공백을 다듬어 저장해 같은 사람에게 대기 중인 초대가 둘 생기지 않고, 형식이 틀린 주소는 422."""
    first = client.post("/api/v1/invites", json={"email": "  Spouse2@Example.COM "})
    assert first.status_code == 201
    assert first.json()["email"] == "spouse2@example.com"
    again = client.post("/api/v1/invites", json={"email": "spouse2@example.com"})
    assert again.json()["id"] == first.json()["id"]
    assert len(client.get("/api/v1/invites").json()) == 1

    for bad in ("abc", "a@b", "a b@c.com", "@example.com"):
        assert client.post("/api/v1/invites", json={"email": bad}).status_code == 422, bad


def test_inviting_a_current_member_is_409(client, gmail_disconnected):
    resp = client.post("/api/v1/invites", json={"email": "SPOUSE1@example.com"})
    assert resp.status_code == 409
    assert "이미 가구에 있는 사람" in resp.json()["detail"]
    assert client.get("/api/v1/invites").json() == []
