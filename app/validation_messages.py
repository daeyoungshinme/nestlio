"""입력 검증 오류(422)의 문구를 한국어로 바꾼다.

pydantic 기본 문구는 영어("Input should be less than 10000000000")이고, 스키마에서 직접 던진 `ValueError`도
"Value error, " 접두어가 붙는다. 화면(`frontend/src/utils/error.ts`)은 `detail[].msg`를 그대로 토스트에 띄우므로
응답을 만들 때 msg만 바꾸고 `type`·`loc`은 그대로 둔다(테스트·화면이 type으로 판단하는 곳이 있어도 깨지지 않게).
"""

from decimal import Decimal
from typing import Any

FALLBACK_MESSAGE = "입력값을 확인해 주세요."
_CUSTOM_PREFIXES = ("Value error, ", "Assertion failed, ")
_FORMAT_TYPES = {
    "int_parsing",
    "int_from_float",
    "int_type",
    "float_parsing",
    "float_type",
    "decimal_parsing",
    "decimal_type",
    "bool_parsing",
    "bool_type",
    "date_parsing",
    "date_from_datetime_parsing",
    "date_type",
    "datetime_parsing",
    "datetime_from_date_parsing",
    "datetime_type",
    "uuid_parsing",
    "uuid_type",
    "string_type",
    "list_type",
    "dict_type",
    "model_type",
    "model_attributes_type",
    "json_invalid",
    "time_parsing",
}


def _num(value: Any) -> str:
    """경계값을 읽기 쉽게 — 10000000000 → "10,000,000,000", 정수로 떨어지는 Decimal은 소수점 없이."""
    try:
        number = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return str(value)
    if number == number.to_integral_value():
        return f"{int(number):,}"
    return f"{number:,f}".rstrip("0")


def korean_message(error: dict) -> str:
    error_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    msg = error.get("msg", "")
    if error_type in ("value_error", "assertion_error"):
        for prefix in _CUSTOM_PREFIXES:
            if msg.startswith(prefix):
                return msg[len(prefix) :]
        return msg or FALLBACK_MESSAGE
    if error_type == "greater_than_equal":
        return f"{_num(ctx.get('ge'))} 이상으로 적어 주세요."
    if error_type == "greater_than":
        return f"{_num(ctx.get('gt'))}보다 크게 적어 주세요."
    if error_type == "less_than_equal":
        return f"{_num(ctx.get('le'))} 이하로 적어 주세요."
    if error_type == "less_than":
        return f"{_num(ctx.get('lt'))}보다 작게 적어 주세요."
    if error_type == "string_too_long":
        return f"{_num(ctx.get('max_length'))}자까지 적을 수 있어요."
    if error_type == "string_too_short":
        min_length = ctx.get("min_length")
        return "비어 있으면 안 돼요." if min_length in (None, 1) else f"{_num(min_length)}자 이상 적어 주세요."
    if error_type == "too_long":
        return f"{_num(ctx.get('max_length'))}개까지 고를 수 있어요."
    if error_type == "too_short":
        return f"{_num(ctx.get('min_length'))}개 이상 골라 주세요."
    if error_type in ("decimal_max_places", "decimal_max_digits", "decimal_whole_digits"):
        return "숫자가 너무 길어요. 자릿수를 확인해 주세요."
    if error_type == "missing":
        return "꼭 넣어야 하는 값이 빠졌어요."
    if error_type in ("literal_error", "enum"):
        return "고를 수 없는 값이에요."
    if error_type in ("extra_forbidden",):
        return "알 수 없는 값이 들어 있어요."
    if error_type in _FORMAT_TYPES:
        return "형식이 맞지 않아요."
    return FALLBACK_MESSAGE


def translate_errors(errors: list[dict]) -> list[dict]:
    return [{**error, "msg": korean_message(error)} for error in errors]
