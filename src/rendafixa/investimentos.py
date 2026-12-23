"""CDB vs LCI/LCA comparison with regressive income tax and IOF.

Taxes implemented (individual investor, Brazilian resident):

* **IR (Imposto de Renda)** - regressive table on *calendar* days held,
  applied to the gross income net of IOF:

  ==================  ========
  Days held           Rate
  ==================  ========
  up to 180           22.5%
  181 to 360          20.0%
  361 to 720          17.5%
  above 720           15.0%
  ==================  ========

* **IOF** - regressive table for redemptions within 30 calendar days, on the
  gross income: day 1 = 96%, day 2 = 93%, ... day 29 = 3%, day 30+ = 0%.

* **LCI / LCA** - exempt from IR for individuals; IOF is not applied here.
  Minimum holding periods set by CMN are *not* enforced by this module.

All rates are inputs; nothing here is a live quote.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

from .arredondamento import truncate, truncate_product
from .calendario import business_days, calendar_days
from .projecao import RatePath, fator_acumulado

IOF_TABLE = [
    96, 93, 90, 86, 83, 80, 76, 73, 70, 66, 63, 60, 56, 53, 50,
    46, 43, 40, 36, 33, 30, 26, 23, 20, 16, 13, 10, 6, 3, 0,
]  # fmt: skip

TAXABLE = {"CDB", "LC", "RDB", "DEBENTURE"}
EXEMPT = {"LCI", "LCA", "CRI", "CRA", "DEBENTURE-INCENTIVADA"}


def ir_rate(days: int) -> float:
    """Regressive income tax rate for ``days`` calendar days held."""
    if days <= 180:
        return 0.225
    if days <= 360:
        return 0.20
    if days <= 720:
        return 0.175
    return 0.15


def iof_rate(days: int) -> float:
    """IOF rate on income for ``days`` calendar days held (0 from day 30)."""
    if days <= 0:
        return 1.0
    if days >= 30:
        return 0.0
    return IOF_TABLE[days - 1] / 100


@dataclass
class Simulation:
    product: str
    principal: float
    start: date
    end: date
    calendar_days: int
    business_days: int
    gross_value: float
    gross_income: float
    iof: float
    ir: float
    net_income: float
    net_value: float
    net_annual_rate: float  # equivalent annual rate, base 252
    label: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def simulate(
    product: str,
    principal: float,
    start: date,
    end: date,
    *,
    cdi: RatePath | float | None = None,
    pct_cdi: float | None = None,
    pre_rate: float | None = None,
    label: str = "",
) -> Simulation:
    """Simulate a post-fixed (``pct_cdi`` of ``cdi``) or pre-fixed investment."""
    product = product.upper()
    if product not in TAXABLE | EXEMPT:
        raise ValueError(f"unknown product {product!r}")
    if principal <= 0:
        raise ValueError("principal must be positive")
    dc = calendar_days(start, end)
    du = business_days(start, end)
    if dc <= 0:
        raise ValueError("end must be after start")
    if pre_rate is not None:
        factor = truncate((1 + pre_rate) ** (du / 252), 8)
    elif cdi is not None and pct_cdi is not None:
        factor = fator_acumulado(start, end, cdi, pct_cdi)
    else:
        raise ValueError("give either pre_rate or (cdi and pct_cdi)")

    gross_value = truncate_product(principal, factor, 2)
    gross_income = round(gross_value - principal, 2)
    if product in TAXABLE:
        iof = truncate_product(max(gross_income, 0), iof_rate(dc), 2)
        ir = truncate_product(max(round(gross_income - iof, 2), 0), ir_rate(dc), 2)
    else:
        iof = ir = 0.0
    net_income = round(gross_income - iof - ir, 2)
    net_value = round(principal + net_income, 2)
    net_annual = (net_value / principal) ** (252 / du) - 1 if du > 0 else 0.0
    return Simulation(
        product,
        principal,
        start,
        end,
        dc,
        du,
        gross_value,
        gross_income,
        iof,
        ir,
        net_income,
        net_value,
        net_annual,
        label
        or (f"{product} {pre_rate * 100:.2f}% pré" if pre_rate is not None else f"{product} {pct_cdi * 100:.0f}% CDI"),
    )


def exempt_equivalent_pct(taxable_pct: float, days: int) -> float:
    """%CDI an exempt product must pay to match a taxable one (ignoring IOF).

    Approximation used in practice: ``pct_exempt = pct_taxable * (1 - IR)``.
    """
    return taxable_pct * (1 - ir_rate(days))


def taxable_equivalent_pct(exempt_pct: float, days: int) -> float:
    """Gross-up: ``pct_taxable = pct_exempt / (1 - IR)``."""
    return exempt_pct / (1 - ir_rate(days))


def compare(offers: list[dict], principal: float, start: date, end: date, cdi: RatePath | float) -> list[Simulation]:
    """Simulate several offers and return them sorted by net value (best first).

    Each offer is a dict like ``{"product": "CDB", "pct_cdi": 1.10}`` or
    ``{"product": "CDB", "pre_rate": 0.13}``.
    """
    sims = []
    for offer in offers:
        if "pre_rate" in offer:
            sims.append(
                simulate(
                    offer["product"], principal, start, end, pre_rate=offer["pre_rate"], label=offer.get("label", "")
                )
            )
        else:
            sims.append(
                simulate(
                    offer["product"],
                    principal,
                    start,
                    end,
                    cdi=cdi,
                    pct_cdi=offer["pct_cdi"],
                    label=offer.get("label", ""),
                )
            )
    return sorted(sims, key=lambda s: s.net_value, reverse=True)
