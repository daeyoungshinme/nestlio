"""설·추석 — 음력이라 양력 날짜가 해마다 옮겨 다닌다. 작년 명절에 쓴 돈이 올해는 언제쯤일지 어림할 때 쓴다."""

import re
from datetime import date

# 명절 당일(한국 기준 — 2027·2028년 설은 중국과 하루 다르다). 범위를 벗어난 해는 양력 같은 날로 본다.
SEOLLAL = [
    date(2023, 1, 22), date(2024, 2, 10), date(2025, 1, 29), date(2026, 2, 17), date(2027, 2, 7), date(2028, 1, 27),
    date(2029, 2, 13), date(2030, 2, 3), date(2031, 1, 23), date(2032, 2, 11), date(2033, 1, 31), date(2034, 2, 19),
    date(2035, 2, 8), date(2036, 1, 28), date(2037, 2, 15), date(2038, 2, 4), date(2039, 1, 24), date(2040, 2, 12),
]  # fmt: skip
CHUSEOK = [
    date(2023, 9, 29), date(2024, 9, 17), date(2025, 10, 6), date(2026, 9, 25), date(2027, 9, 15), date(2028, 10, 3),
    date(2029, 9, 22), date(2030, 9, 12), date(2031, 10, 1), date(2032, 9, 19), date(2033, 9, 8), date(2034, 9, 27),
    date(2035, 9, 16), date(2036, 10, 4), date(2037, 9, 24), date(2038, 9, 13), date(2039, 10, 2), date(2040, 9, 21),
]  # fmt: skip

# "설비"·"건설"·"설명"은 설이 아니다
_SEOLLAL_WORD = re.compile(r"(?<![가-힣])설(?![가-힣])|(?<![가-힣])설(?=날|명절|선물|연휴|용돈|차례)|세뱃돈")
_CHUSEOK_WORD = re.compile(r"추석|한가위")
# 명절 준비·정리로 볼 만한 거리(일) — 이보다 멀면 이름만 명절인 지출이다
_NEAR_DAYS = 30


def next_year_date(spent_on: date, text: str) -> date | None:
    """`text`(메모·카테고리)가 명절 지출을 가리키면, 같은 명절 기준으로 이듬해 같은 때의 날짜. 아니면 None."""
    if _CHUSEOK_WORD.search(text):
        calendars = [CHUSEOK]
    elif _SEOLLAL_WORD.search(text):
        calendars = [SEOLLAL]
    elif "명절" in text:
        calendars = [SEOLLAL, CHUSEOK]
    else:
        return None
    distance, this, following = min(
        (abs(spent_on - this), this, following) for days in calendars for this, following in zip(days, days[1:], strict=False)
    )
    return following + (spent_on - this) if distance.days <= _NEAR_DAYS else None
