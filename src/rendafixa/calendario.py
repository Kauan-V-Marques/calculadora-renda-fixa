"""Brazilian business-day calendar (B3 / ANBIMA national holidays, 252-day basis).

The holiday set reproduces the *national* holidays used by ANBIMA for counting
business days ("dias úteis") in the domestic fixed income market:

Fixed-date holidays
    01/01 Confraternização Universal, 21/04 Tiradentes, 01/05 Dia do Trabalho,
    07/09 Independência, 12/10 Nossa Senhora Aparecida, 02/11 Finados,
    15/11 Proclamação da República, 20/11 Dia Nacional de Zumbi e da Consciência
    Negra (national holiday since 2024, Lei 14.759/2023), 25/12 Natal.

Easter-based (moveable) holidays
    Carnival Monday and Tuesday (Easter - 48 and - 47 days), Good Friday
    (Easter - 2) and Corpus Christi (Easter + 60).

Convention: ``business_days(start, end)`` counts the business days in the
half-open interval ``[start, end)`` - the start date counts, the end date does
not. This is the usual convention for the "du" used in the exponent
``du/252`` of Brazilian fixed income pricing formulas (settlement date counts,
maturity date does not).
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

BASE_DU = 252

_FIXED = [
    (1, 1, "Confraternização Universal"),
    (4, 21, "Tiradentes"),
    (5, 1, "Dia do Trabalho"),
    (9, 7, "Independência do Brasil"),
    (10, 12, "Nossa Senhora Aparecida"),
    (11, 2, "Finados"),
    (11, 15, "Proclamação da República"),
    (12, 25, "Natal"),
]


def easter(year: int) -> date:
    """Gregorian Easter Sunday (Meeus/Jones/Butcher algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    month, day = divmod(h + ll - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=512)
def holidays_of_year(year: int) -> dict[date, str]:
    """Return ``{date: name}`` with the national holidays of ``year``."""
    out = {date(year, m, d): name for m, d, name in _FIXED}
    if year >= 2024:
        out[date(year, 11, 20)] = "Dia Nacional de Zumbi e da Consciência Negra"
    e = easter(year)
    out[e - timedelta(days=48)] = "Carnaval (segunda-feira)"
    out[e - timedelta(days=47)] = "Carnaval (terça-feira)"
    out[e - timedelta(days=2)] = "Sexta-feira Santa"
    out[e + timedelta(days=60)] = "Corpus Christi"
    return dict(sorted(out.items()))


def is_holiday(d: date) -> bool:
    return d in holidays_of_year(d.year)


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and not is_holiday(d)


def next_business_day(d: date) -> date:
    """``d`` itself if it is a business day, otherwise the following one."""
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def previous_business_day(d: date) -> date:
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def add_business_days(d: date, n: int) -> date:
    """Move ``n`` business days from ``d`` (``n`` may be negative)."""
    step = 1 if n >= 0 else -1
    remaining = abs(n)
    while remaining:
        d += timedelta(days=step)
        if is_business_day(d):
            remaining -= 1
    return d


def business_days(start: date, end: date) -> int:
    """Number of business days in ``[start, end)``; negative if ``end < start``."""
    if end < start:
        return -business_days(end, start)
    # Whole weeks first (5 weekdays each), then the remainder, then holidays.
    total_days = (end - start).days
    weeks, rest = divmod(total_days, 7)
    count = weeks * 5
    wd = start.weekday()
    for i in range(rest):
        if (wd + i) % 7 < 5:
            count += 1
    for year in range(start.year, end.year + 1):
        for h in holidays_of_year(year):
            if start <= h < end and h.weekday() < 5:
                count -= 1
    return count


def calendar_days(start: date, end: date) -> int:
    return (end - start).days


def year_fraction_252(start: date, end: date) -> float:
    """``du / 252``."""
    return business_days(start, end) / BASE_DU
