from datetime import date

import pytest

from app.utils.lunar_holidays import CHUSEOK, SEOLLAL, next_year_date


def test_tables_have_one_day_per_year_in_order():
    for days in (SEOLLAL, CHUSEOK):
        assert [d.year for d in days] == list(range(2023, 2041))


@pytest.mark.parametrize(
    "spent_on,text,expected",
    [
        (date(2025, 10, 6), "추석 용돈", date(2026, 9, 25)),
        (date(2025, 9, 28), "한가위 선물", date(2026, 9, 17)),  # 여드레 전에 샀으면 올해도 여드레 전
        (date(2026, 2, 10), "설 선물", date(2027, 1, 31)),
        (date(2025, 1, 29), "설날", date(2026, 2, 17)),
        (date(2025, 10, 1), "명절비", date(2026, 9, 20)),  # 이름만 명절이면 가까운 쪽
        (date(2026, 2, 1), "명절비", date(2027, 1, 22)),
        (date(2025, 6, 1), "명절비", None),  # 명절과 먼 날
        (date(2026, 1, 5), "설 선물", None),
        (date(2026, 2, 10), "보일러 설비", None),
        (date(2026, 2, 10), "설명회 참가비", None),
        (date(2026, 2, 10), "건설 공제", None),
        (date(2026, 2, 10), "", None),
        (date(2040, 2, 12), "설날", None),  # 표 밖
    ],
)
def test_next_year_date(spent_on, text, expected):
    assert next_year_date(spent_on, text) == expected
