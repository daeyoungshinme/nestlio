"""한국 공휴일 — 반복 내역이 주말·공휴일에 걸리면 은행 자동이체처럼 앞뒤 평일로 옮겨 적을 때 쓴다.

관공서의 공휴일에 관한 규정(2026 개정 — 노동절·제헌절 포함)의 정기 공휴일과 대체공휴일만 계산한다. 선거일·임시공휴일은
미리 알 수 없어 넣지 않는다. 음력 날(설·추석·부처님오신날)은 표에 있는 해(2023~2040)만 알고, 그 밖의 해는 양력 공휴일과
주말만 본다.
"""

from datetime import date, timedelta
from functools import lru_cache

from app.utils.lunar_holidays import CHUSEOK, SEOLLAL

# 부처님오신날(음력 4월 8일)
BUDDHA = [
    date(2023, 5, 27), date(2024, 5, 15), date(2025, 5, 5), date(2026, 5, 24), date(2027, 5, 13), date(2028, 5, 2),
    date(2029, 5, 20), date(2030, 5, 9), date(2031, 5, 28), date(2032, 5, 16), date(2033, 5, 6), date(2034, 5, 25),
    date(2035, 5, 15), date(2036, 5, 3), date(2037, 5, 22), date(2038, 5, 11), date(2039, 4, 30), date(2040, 5, 18),
]  # fmt: skip

# 대체공휴일이 없는 양력 공휴일(신정·현충일)과 있는 것 — 노동절·제헌절은 2026년부터 공휴일
_PLAIN = [(1, 1), (6, 6)]
_SUBSTITUTED = [(3, 1), (5, 5), (8, 15), (10, 3), (10, 9), (12, 25)]
_SUBSTITUTED_FROM_2026 = [(5, 1), (7, 17)]

# 반복 내역을 옮기는 거리의 상한(일) — 가장 긴 연휴(추석·개천절·한글날이 이어지고 주말이 낀 경우)보다 넉넉히
MAX_SHIFT_DAYS = 14


def _by_year(days: list[date]) -> dict[int, date]:
    return {d.year: d for d in days}


_SEOLLAL, _CHUSEOK, _BUDDHA = _by_year(SEOLLAL), _by_year(CHUSEOK), _by_year(BUDDHA)


def _first_free_weekday(after: date, taken: set[date]) -> date:
    day = after + timedelta(days=1)
    while day.weekday() >= 5 or day in taken:
        day += timedelta(days=1)
    return day


@lru_cache(maxsize=64)
def holidays_in(year: int) -> frozenset[date]:
    """그해 공휴일(주말은 따로 본다). 대체공휴일은 "다음 첫 번째 비공휴일"(평일)로 — 설·추석 연휴는 일요일이나 다른
    공휴일과 겹친 날 수만큼, 그 밖의 대체 대상은 토·일이나 다른 공휴일과 겹치면 하루."""
    lunar_groups = [
        [center + timedelta(days=offset) for offset in (-1, 0, 1)]
        for center in (_SEOLLAL.get(year), _CHUSEOK.get(year))
        if center is not None
    ]
    lunar_days = {day for group in lunar_groups for day in group}
    solar = [date(year, m, d) for m, d in _SUBSTITUTED + (_SUBSTITUTED_FROM_2026 if year >= 2026 else [])]
    if year in _BUDDHA:
        solar.append(_BUDDHA[year])
    others = set(solar) | {date(year, m, d) for m, d in _PLAIN}
    taken = lunar_days | others

    for group in lunar_groups:
        overlapping = sum(1 for day in group if day.weekday() == 6 or day in others)
        last = max(group)
        for _ in range(overlapping):
            last = _first_free_weekday(last, taken)
            taken.add(last)
    seen: set[date] = set()
    for day in sorted(solar):
        # 같은 날 두 공휴일(어린이날·부처님오신날)은 대체공휴일 하루. 설·추석과 겹친 날은 연휴 쪽에서 이미 셌다.
        if day in seen or day in lunar_days:
            continue
        seen.add(day)
        if day.weekday() >= 5 or sum(1 for other in solar if other == day) > 1:
            taken.add(_first_free_weekday(day, taken))
    return frozenset(taken)


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and day not in holidays_in(day.year)


def shift_to_business_day(day: date, rule: str | None) -> date:
    """주말·공휴일이면 `rule`대로 옮긴 날 — "next"는 다음 평일, "prev"는 전 평일, 그 밖("none"·None)은 그대로."""
    if rule not in ("next", "prev"):
        return day
    step = timedelta(days=1 if rule == "next" else -1)
    while not is_business_day(day):
        day += step
    return day
