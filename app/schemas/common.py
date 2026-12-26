import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import Form, Path, Query
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints

from app.constants.benchmark_groups import BENCHMARK_GROUPS
from app.utils.dates import KST

BenchmarkGroup = Literal[tuple(BENCHMARK_GROUPS)]  # type: ignore[valid-type]
# 카테고리 type = 지출 섹션(app/constants/sections.py EXPENSE_SECTIONS와 같은 값).
CategoryType = Literal["fixed", "variable", "irregular"]


def _blank_to_zero(v: object) -> object:
    if isinstance(v, str) and v.strip() == "":
        return "0"
    return v


# <input type="number">를 지워 "0원"을 의도한 경우 e.target.value는 ""가 되어 그대로 전송된다 —
# Decimal은 빈 문자열을 파싱할 수 없어 422가 나므로, 입력 폼의 금액 필드(*In 스키마)는 이 타입으로
# target_amount 등을 선언해 빈 문자열을 0으로 취급한다.
# 범위는 저장 컬럼 정밀도와 맞춘다 — Postgres는 Numeric 범위를 넘으면 DataError(500)를 내고 테스트용
# SQLite는 이를 무시해 테스트로는 잡히지 않으므로 스키마에서 422로 막는다. Numeric(p, 2)의 정수부는
# p-2자리라 max_digits(입력값의 총 자릿수)로는 못 막고("10000000000"은 11자리지만 Numeric(12,2) 초과)
# lt 경계로 막는다.
# - KrwAmount: Numeric(12, 2) 컬럼(거래·반복지출·월 목표·월 저축액 등), 음수 불가
# - KrwBalance: Numeric(14, 2) 컬럼(상품·대출 잔액, 목표 총액 등), 음수 불가
# - SignedKrwBalance: 계좌 잔액처럼 마이너스(마이너스통장 등)가 정상인 Numeric(14, 2) 값
_NUMERIC_12_2 = Decimal(10) ** 10
_NUMERIC_14_2 = Decimal(10) ** 12
NUMERIC_14_2_MAX = _NUMERIC_14_2
KrwAmount = Annotated[Decimal, BeforeValidator(_blank_to_zero), Field(ge=0, lt=_NUMERIC_12_2, decimal_places=2)]
KrwBalance = Annotated[Decimal, BeforeValidator(_blank_to_zero), Field(ge=0, lt=_NUMERIC_14_2, decimal_places=2)]
SignedKrwBalance = Annotated[
    Decimal, BeforeValidator(_blank_to_zero), Field(gt=-_NUMERIC_14_2, lt=_NUMERIC_14_2, decimal_places=2)
]
# 연이율·기대수익률 같은 Numeric(5, 2) 퍼센트 값.
Pct = Annotated[Decimal, Field(gt=-1000, lt=1000, decimal_places=2)]


def bounded_str(max_length: int) -> Any:
    """String(N) 컬럼에 그대로 저장되는 입력 문자열 — 길이를 넘기면 Postgres가 DataError(500)를 낸다."""
    return Annotated[str, StringConstraints(max_length=max_length)]

# 'YYYY-MM' 입력 — 월 문자열은 String(7) 컬럼에 그대로 저장되고 문자열 min/max·동등 비교로 기간을 판정하므로
# "2026-9" 같은 값이 들어오면 조용히 어긋나고, 형식이 아예 틀리면 parse_year_month에서 500이 난다.
# 입력 스키마(*In)와 쿼리 파라미터에만 쓰고, 출력 스키마는 서버가 만든 값이라 str 그대로 둔다.
YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]


def _unique_year_months(items: list) -> list:
    """월별 목표 목록에 같은 달이 두 번 있으면 422 — 그대로 저장하면 월별 유니크 제약에서 IntegrityError(500)가 난다."""
    seen: set[str] = set()
    for item in items:
        if item.year_month in seen:
            raise ValueError(f"{item.year_month} 금액이 두 번 들어 있습니다.")
        seen.add(item.year_month)
    return items


def monthly_targets_list(item_type: Any, max_length: int) -> Any:
    """`year_month`를 가진 월별 목표 입력 목록 — 길이 상한 + 같은 달 중복 금지."""
    return Annotated[list[item_type], Field(max_length=max_length), AfterValidator(_unique_year_months)]


def reject_explicit_nulls(data: Any, fields: dict[str, str]) -> Any:
    """수정(`*UpdateIn`) 스키마의 `mode="before"` 검사: 칸을 **생략**하면 "그대로"지만 `null`을 보내면 NOT NULL 컬럼에
    None이 들어가 500(IntegrityError·AttributeError)이 난다 — 비울 수 없는 칸의 명시적 null을 422로 막는다.
    `fields`는 칸 이름 → 화면 이름(문구가 그대로 토스트에 뜨므로 영어 칸 이름을 보이지 않는다)."""
    if isinstance(data, dict):
        nulls = [label for field, label in fields.items() if field in data and data[field] is None]
        if nulls:
            raise ValueError(f"{', '.join(nulls)}은(는) 비워 둘 수 없어요.")
    return data


def check_plan_year(year: int, start_month: str, end_month: str, monthly_targets: list) -> None:
    """연간 계획(그 해 하나) 입력의 기간·월별 목표가 모두 `year` 안인지 — 다른 해의 달이 섞이면 그 해 연간 화면엔 안 보이고
    그 달 예산(budget_service는 year_month로만 거른다)에만 합산된다. 어긋나면 ValueError(422)."""
    prefix = f"{year:04d}-"
    if not (start_month.startswith(prefix) and end_month.startswith(prefix)):
        raise ValueError(f"기간은 {year}년 안이어야 합니다.")
    if start_month > end_month:
        raise ValueError("시작 월이 종료 월보다 늦습니다.")
    outside = sorted({t.year_month for t in monthly_targets if not t.year_month.startswith(prefix)})
    if outside:
        raise ValueError(f"{year}년이 아닌 달의 금액이 있습니다: {', '.join(outside)}")

# Postgres INTEGER(id·FK·정렬·연도 등) 범위 — 넘으면 Postgres는 DataError(500)를 내지만 테스트 SQLite는 받아 주므로
# 스키마에서 422로 막는다. 입력 스키마의 int 필드는 이것(또는 더 좁은 Field 범위)을 쓴다(test_schemas_krw_amount 가드).
_DB_INT_MIN, _DB_INT_MAX = -(2**31), 2**31 - 1
DbInt = Annotated[int, Field(ge=_DB_INT_MIN, le=_DB_INT_MAX)]
# 경로·쿼리의 id도 같다 — `/transactions/99999999999`가 `::INTEGER` 캐스팅에서 500이 되지 않고 422가 되게
# (tests/test_route_int_params.py가 범위 없는 int 파라미터를 잡는다).
DbIntPath = Annotated[int, Path(ge=_DB_INT_MIN, le=_DB_INT_MAX)]
OptionalDbIntQuery = Annotated[int | None, Query(ge=_DB_INT_MIN, le=_DB_INT_MAX)]
OptionalDbIntForm = Annotated[int | None, Form(ge=_DB_INT_MIN, le=_DB_INT_MAX)]
# 금액 범위 쿼리(가계부 필터) — Numeric(12,2) 비교라 범위 밖 값은 Postgres에서 500이 아니라 422로
OptionalKrwAmountQuery = Annotated[Decimal | None, Query(ge=0, lt=_NUMERIC_12_2)]

# 계획·보고서 연도 — date(year, 1, 1)이 되는 값이라 0이나 10000이면 year_bounds에서 ValueError(500)가 난다.
# 쿼리 파라미터는 FastAPI Query(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)로 같은 범위를 쓴다.
PLAN_YEAR_MIN, PLAN_YEAR_MAX = 2000, 2100
PlanYear = Annotated[int, Field(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)]
PlanYearPath = Annotated[int, Path(ge=PLAN_YEAR_MIN, le=PLAN_YEAR_MAX)]


def _to_kst_wall_clock(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(KST).replace(tzinfo=None)
    return value.replace(microsecond=0)


# 사용자가 입력하는 시각 — 앱은 naive datetime을 KST 벽시계로 다룬다(루트 CLAUDE.md "날짜"). 오프셋이 붙어 오면
# KST로 옮겨 떼고(그대로 두면 Postgres `timestamp`가 세션 TZ(UTC)로 바꿔 저장한다), 초 미만은 버린다 —
# 리마인더 dedup 키(`occurrence.isoformat()`)가 NotificationLog.year_month String(20)을 넘지 않게.
KstWallClock = Annotated[datetime, AfterValidator(_to_kst_wall_clock)]


class TotalsOut(BaseModel):
    income: Decimal
    expense: Decimal
    fixed: Decimal
    variable: Decimal
    irregular: Decimal
    savings: Decimal


class OwnerTotalsOut(BaseModel):
    """거래를 *기록한* 사람(user_id)이 아니라 거래가 실제로 *속한* 사람(owner_user_id) 기준 집계 — owner_user_id가 없으면 부부 공통 지출이며 display_name은
    "공통"이 된다."""

    owner_user_id: uuid.UUID | None
    display_name: str
    income: Decimal
    expense: Decimal
    savings: Decimal
    savings_investment: Decimal


class CategoryAmountOut(BaseModel):
    category_id: int
    name: str
    color: str
    type: CategoryType
    amount: Decimal


class CategoryBenchmarkRowOut(BaseModel):
    group: BenchmarkGroup
    label: str
    amount: Decimal
    pct: float
    benchmark_pct: float
    status: Literal["ok", "warn"]


class TrendRowOut(BaseModel):
    year_month: str
    income: Decimal
    expense: Decimal
    fixed: Decimal
    variable: Decimal
    irregular: Decimal
