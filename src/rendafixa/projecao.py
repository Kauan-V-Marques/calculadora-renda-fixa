"""CDI / Selic accrual and projection (base 252).

Convention implemented
----------------------
* Daily rate from an annual rate: ``TD = (1 + r) ** (1/252) - 1``, rounded
  at 8 decimal places (as B3 publishes the daily DI rate).
* Daily factor for an instrument paying ``p`` percent of the index:
  ``1 + TD * p``.
* Accumulated factor = product of the daily factors, truncated at 8 decimal
  places at the end (``fator_acumulado``).

Rates are always *inputs*. A rate path is a list of ``(start_date, annual_rate)``
pairs, e.g. a hypothetical Copom scenario; each rate is valid from its date
until the next one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from .arredondamento import round_half_up, truncate, truncate_product
from .calendario import BASE_DU, is_business_day

RatePath = Sequence[tuple[date, float]]


def daily_rate(annual: float) -> float:
    """``(1 + annual) ** (1/252) - 1`` rounded at 8 decimals."""
    return round_half_up((1 + annual) ** (1 / BASE_DU) - 1, 8)


def annual_from_daily(td: float) -> float:
    return (1 + td) ** BASE_DU - 1


def rate_on(path: RatePath, d: date) -> float:
    """Annual rate in force on date ``d`` according to ``path``."""
    ordered = sorted(path)
    if not ordered or d < ordered[0][0]:
        raise ValueError(f"rate path does not cover {d}")
    current = ordered[0][1]
    for start, rate in ordered:
        if start <= d:
            current = rate
        else:
            break
    return current


@dataclass
class AccrualRow:
    day: date
    annual_rate: float
    daily_rate: float
    daily_factor: float
    accumulated: float


def accrual_schedule(start: date, end: date, path: RatePath | float, pct: float = 1.0) -> list[AccrualRow]:
    """Day-by-day accrual over the business days in ``[start, end)``.

    ``path`` may be a constant annual rate or a rate path. ``pct`` is the share
    of the index paid (``1.10`` = 110% do CDI).
    """
    if isinstance(path, (int, float)):
        path = [(start, float(path))]
    rows: list[AccrualRow] = []
    acc = 1.0
    d = start
    while d < end:
        if is_business_day(d):
            annual = rate_on(path, d)
            td = daily_rate(annual)
            factor = 1 + td * pct
            acc *= factor
            rows.append(AccrualRow(d, annual, td, factor, acc))
        d += timedelta(days=1)
    return rows


def fator_acumulado(start: date, end: date, path: RatePath | float, pct: float = 1.0) -> float:
    """Accumulated factor over ``[start, end)``, truncated at 8 decimals."""
    rows = accrual_schedule(start, end, path, pct)
    return truncate(rows[-1].accumulated, 8) if rows else 1.0


def fator_constante(annual: float, du: int, pct: float = 1.0) -> float:
    """Closed form for a constant rate: ``(1 + TD * pct) ** du`` (trunc 8)."""
    return truncate((1 + daily_rate(annual) * pct) ** du, 8)


def taxa_anual_equivalente(annual_index: float, pct: float) -> float:
    """Annual rate equivalent to ``pct`` of an index: ``(1 + TD*pct)**252 - 1``."""
    return (1 + daily_rate(annual_index) * pct) ** BASE_DU - 1


def projetar_saldo(principal: float, start: date, end: date, path: RatePath | float, pct: float = 1.0) -> float:
    """Gross balance at ``end`` (truncated at 2 decimals, R$ cents)."""
    return truncate_product(principal, fator_acumulado(start, end, path, pct), 2)
