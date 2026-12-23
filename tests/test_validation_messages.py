"""422 검증 오류 문구 — 화면이 `detail[].msg`를 그대로 토스트에 띄우므로 영어 기본 문구·"Value error, " 접두어가
나가지 않게 한국어로 바꾼다(app/validation_messages.py, 핸들러는 app/exception_handlers.py)."""

import pytest

from app.validation_messages import FALLBACK_MESSAGE, korean_message


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ({"type": "value_error", "msg": "Value error, 이메일 주소를 확인해 주세요."}, "이메일 주소를 확인해 주세요."),
        ({"type": "less_than", "ctx": {"lt": 10000000000}}, "10,000,000,000보다 작게 적어 주세요."),
        ({"type": "less_than", "ctx": {"lt": "100"}}, "100보다 작게 적어 주세요."),
        ({"type": "greater_than_equal", "ctx": {"ge": 1}}, "1 이상으로 적어 주세요."),
        ({"type": "greater_than", "ctx": {"gt": "-1000"}}, "-1,000보다 크게 적어 주세요."),
        ({"type": "less_than_equal", "ctx": {"le": 0.5}}, "0.5 이하로 적어 주세요."),
        ({"type": "string_too_long", "ctx": {"max_length": 255}}, "255자까지 적을 수 있어요."),
        ({"type": "string_too_short", "ctx": {"min_length": 1}}, "비어 있으면 안 돼요."),
        ({"type": "too_long", "ctx": {"max_length": 50}}, "50개까지 고를 수 있어요."),
        ({"type": "missing"}, "꼭 넣어야 하는 값이 빠졌어요."),
        ({"type": "literal_error"}, "고를 수 없는 값이에요."),
        ({"type": "int_parsing"}, "형식이 맞지 않아요."),
        ({"type": "date_from_datetime_parsing"}, "형식이 맞지 않아요."),
        ({"type": "something_new", "msg": "Some English"}, FALLBACK_MESSAGE),
    ],
)
def test_korean_message(error, expected):
    assert korean_message(error) == expected


def test_api_422_is_korean_and_keeps_shape(client):
    resp = client.post("/api/v1/loans", json={"name": "대출", "interest_rate": "150"})
    assert resp.status_code == 422
    (error,) = resp.json()["detail"]
    assert error["type"] == "less_than"
    assert error["loc"] == ["body", "interest_rate"]
    assert error["msg"] == "100보다 작게 적어 주세요."


def test_api_422_custom_validator_has_no_english_prefix(client):
    resp = client.post("/api/v1/invites", json={"email": "abc"})
    assert resp.status_code == 422
    assert [e["msg"] for e in resp.json()["detail"]] == ["이메일 주소를 확인해 주세요."]


def test_query_param_422_is_korean_too(client):
    resp = client.get("/api/v1/transactions/99999999999/duplicate")
    assert resp.status_code == 422
    assert "Input should" not in resp.text
