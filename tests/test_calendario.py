"""Business-day calendar tests. Every expected value is derived by hand below."""

from datetime import date, timedelta

import pytest

from rendafixa.calendario import (
    add_business_days,
    business_days,
    easter,
    holidays_of_year,
    is_business_day,
    next_business_day,
    previous_business_day,
    year_fraction_252,
)


@pytest.mark.parametrize(
    "year, expected",
    [
        (2000, date(2000, 4, 23)),
        (2019, date(2019, 4, 21)),
        (2024, date(2024, 3, 31)),
        (2025, date(2025, 4, 20)),
        (2026, date(2026, 4, 5)),
        (2027, date(2027, 3, 28)),
        (2038, date(2038, 4, 25)),
    ],
)
def test_easter_known_dates(year, expected):
    assert easter(year) == expected


def test_moveable_holidays_2026():
    # Easter 2026 = 05/Apr. Carnival = Easter-48/-47 = 16 and 17/Feb,
    # Good Friday = 03/Apr, Corpus Christi = Easter+60 = 04/Jun.
    h = holidays_of_year(2026)
    for d in [date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3), date(2026, 6, 4)]:
        assert d in h


def test_consciencia_negra_only_from_2024():
    assert date(2023, 11, 20) not in holidays_of_year(2023)
    assert date(2024, 11, 20) in holidays_of_year(2024)


def test_holiday_count():
    # 8 fixed + Consciência Negra (from 2024) + 4 moveable = 13
    assert len(holidays_of_year(2026)) == 13
    assert len(holidays_of_year(2023)) == 12


@pytest.mark.parametrize(
    "year, expected",
    [
        # 2025: 261 weekdays. Holidays on weekdays: 01/01 Wed, 03-04/03 Carnival,
        # 18/04 Fri, 21/04 Mon, 01/05 Thu, 19/06 Thu, 20/11 Thu, 25/12 Thu = 9
        # -> 261 - 9 = 252.
        (2025, 252),
        # 2026: 261 weekdays. Weekday holidays: 01/01, 16-17/02, 03/04, 21/04,
        # 01/05, 04/06, 07/09, 12/10, 02/11, 20/11, 25/12 = 12 (15/11 is Sunday)
        # -> 261 - 12 = 249.
        (2026, 249),
        # 2024 (leap year, starts Monday): 262 weekdays. Weekday holidays:
        # 01/01, 12-13/02, 29/03, 01/05, 30/05, 12/10 is Sat (no), 02/11 Sat (no),
        # 15/11 Fri, 20/11 Wed, 25/12 Wed, 21/04 Sun (no), 07/09 Sat (no) = 9 -> 253.
        (2024, 253),
    ],
)
def test_business_days_per_year(year, expected):
    assert business_days(date(year, 1, 1), date(year + 1, 1, 1)) == expected


def test_carnival_week():
    # Fri 13/02/2026 -> Fri 20/02/2026: interval [13, 20) has Fri 13, Mon 16 (holiday),
    # Tue 17 (holiday), Wed 18, Thu 19 -> 3 business days.
    assert business_days(date(2026, 2, 13), date(2026, 2, 20)) == 3


def test_convention_start_inclusive_end_exclusive():
    mon, tue = date(2027, 1, 4), date(2027, 1, 5)
    assert business_days(mon, tue) == 1
    assert business_days(mon, mon) == 0
    assert business_days(tue, mon) == -1


def test_adjusting_end_to_next_business_day_does_not_change_count():
    # Payment on 01/01 (holiday) is settled on the next business day; du is identical.
    s = date(2026, 6, 1)
    assert business_days(s, date(2027, 1, 1)) == business_days(s, next_business_day(date(2027, 1, 1)))


def test_business_days_matches_brute_force():
    start = date(2023, 12, 1)
    for n in range(0, 900, 37):
        end = start + timedelta(days=n)
        brute = sum(is_business_day(start + timedelta(days=i)) for i in range(n))
        assert business_days(start, end) == brute


def test_next_previous_and_add():
    assert next_business_day(date(2026, 12, 25)) == date(2026, 12, 28)  # Fri holiday -> Mon
    assert previous_business_day(date(2026, 12, 27)) == date(2026, 12, 24)
    assert add_business_days(date(2026, 12, 24), 1) == date(2026, 12, 28)
    assert add_business_days(date(2026, 12, 28), -1) == date(2026, 12, 24)
    assert add_business_days(date(2026, 12, 28), 0) == date(2026, 12, 28)


def test_year_fraction():
    assert year_fraction_252(date(2025, 1, 1), date(2026, 1, 1)) == 1.0
