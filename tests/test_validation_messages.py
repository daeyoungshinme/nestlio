"""422 검증 오류 문구 — 화면이 `detail[].msg`를 그대로 토스트에 띄우므로 영어 기본 문구·"Value error, " 접두어가
나가지 않게 한국어로 바꾼다(app/validation_messages.py, 핸들러는 app/exception_handlers.py)."""

import pytest

from app.validation_messages import FALLBACK_MESSAGE, korean_message, labeled_message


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
    assert error["msg"] == "이자율: 100보다 작게 적어 주세요."


def test_api_422_custom_validator_has_no_english_prefix(client):
    resp = client.post("/api/v1/invites", json={"email": "abc"})
    assert resp.status_code == 422
    assert [e["msg"] for e in resp.json()["detail"]] == ["이메일 주소를 확인해 주세요."]


def test_query_param_422_is_korean_too(client):
    resp = client.get("/api/v1/transactions/99999999999/duplicate")
    assert resp.status_code == 422
    assert "Input should" not in resp.text


def _recurring(client, seeded_db) -> dict:
    return client.post(
        "/api/v1/recurring",
        json={"name": "넷플릭스", "category_id": seeded_db["food"].id, "amount": "17000",
              "frequency": "monthly", "start_date": "2026-07-01"},
    ).json()


def test_explicit_null_message_names_fields_in_korean(client, seeded_db):
    created = _recurring(client, seeded_db)
    resp = client.put(f"/api/v1/recurring/{created['id']}", json={"name": None, "category_id": None})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["msg"] == "이름, 카테고리은(는) 비워 둘 수 없어요."


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        ([], "매달 적을 날짜를 하나 이상 골라 주세요."),
        ([0], "매달 적을 날짜는 1~31일 중에서 골라 주세요."),
        ([5, 5], "매달 적을 날짜가 두 번 들어 있어요."),
    ],
)
def test_days_of_month_messages_have_no_field_name(client, seeded_db, days, expected):
    created = _recurring(client, seeded_db)
    resp = client.put(f"/api/v1/recurring/{created['id']}", json={"days_of_month": days})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["msg"] == expected


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        # 목록 안 칸은 그 칸 이름으로
        ({"type": "greater_than_equal", "loc": ["body", "monthly_targets", 3, "target_amount"], "ctx": {"ge": 0}},
         "월 금액: 0 이상으로 적어 주세요."),
        ({"type": "missing", "loc": ["body", "amount"]}, "금액: 꼭 넣어야 하는 값이 빠졌어요."),
        ({"type": "string_too_long", "loc": ["query", "q"], "ctx": {"max_length": 100}}, "검색어: 100자까지 적을 수 있어요."),
        # 표에 없는 칸(id 등)은 영어 이름을 보이지 않도록 붙이지 않는다
        ({"type": "less_than_equal", "loc": ["path", "transaction_id"], "ctx": {"le": 2147483647}},
         "2,147,483,647 이하로 적어 주세요."),
        # 스키마가 직접 쓴 문구는 이미 칸을 말한다
        ({"type": "value_error", "loc": ["body", "email"], "msg": "Value error, 이메일 주소를 확인해 주세요."},
         "이메일 주소를 확인해 주세요."),
        ({"type": "less_than", "ctx": {"lt": 1}}, "1보다 작게 적어 주세요."),
        # 줄로 받는 목록(붙여넣은 명단)은 몇 번째 줄인지도
        ({"type": "greater_than", "loc": ["body", "rows", 2, "amount"], "ctx": {"gt": 0}}, "3번째 줄 금액: 0보다 크게 적어 주세요."),
        ({"type": "value_error", "loc": ["body", "rows", 0, "memo"], "msg": "Value error, 직접 쓴 문구"}, "1번째 줄: 직접 쓴 문구"),
    ],
)
def test_labeled_message(error, expected):
    assert labeled_message(error) == expected
