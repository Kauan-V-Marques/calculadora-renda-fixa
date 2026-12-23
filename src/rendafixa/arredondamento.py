"""Truncation / rounding helpers.

ANBIMA's pricing methodology specifies, for each intermediate quantity, whether
it is *truncated* (digits beyond ``n`` are dropped) or *rounded* (half-up) at a
given number of decimal places. Floats are converted through ``repr`` into
``Decimal`` so that ``truncate(0.29, 2)`` returns ``0.29`` and not ``0.28``.
"""

from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal


def _q(n: int) -> Decimal:
    return Decimal(1).scaleb(-n)


def truncate(x: float, n: int) -> float:
    """Truncate ``x`` to ``n`` decimal places (towards zero)."""
    return float(Decimal(repr(x)).quantize(_q(n), rounding=ROUND_DOWN))


def truncate_product(a: float, b: float, n: int) -> float:
    """Truncate ``a * b`` to ``n`` decimal places, multiplying in exact decimal.

    The binary product can land just below the true value (``3.0 * 0.15`` is
    ``0.44999...``), and truncating it would lose one unit in the last place.
    """
    return float((Decimal(repr(a)) * Decimal(repr(b))).quantize(_q(n), rounding=ROUND_DOWN))


def round_half_up(x: float, n: int) -> float:
    """Round ``x`` to ``n`` decimal places, ties away from zero."""
    return float(Decimal(repr(x)).quantize(_q(n), rounding=ROUND_HALF_UP))
