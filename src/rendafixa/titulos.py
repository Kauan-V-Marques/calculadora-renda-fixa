"""Tesouro Direto / federal government bond pricing (LTN, NTN-F, LFT, NTN-B).

Conventions implemented (see ``docs/metodologia.md`` for the full derivation):

=========  ===========================================================  ======================
Bond       Formula                                                      Truncation / rounding
=========  ===========================================================  ======================
LTN        ``PU = 1000 / (1 + y) ** (du/252)``                          exponent trunc 14; PU trunc 6
NTN-F      ``PU = sum(C_i / (1 + y) ** (du_i/252))``,                   exponent trunc 14;
           ``C = 48.80885`` (10% p.a. semiannual), last ``C + 1000``    each PV round 9; PU trunc 6
LFT        ``cot = 100 / (1 + y) ** (du/252)``; ``PU = VNA * cot/100``  cot trunc 4; PU trunc 6
NTN-B      ``cot = sum(c_i / (1 + y) ** (du_i/252))``,                  coupon 2.956301 (6% p.a.
           ``c = 2.956301``, last ``c + 100``; ``PU = VNA * cot/100``   semiannual, round 6);
                                                                        each PV round 10;
                                                                        cot trunc 4; PU trunc 6
NTN-B P    same as NTN-B without intermediate coupons                   cot trunc 4; PU trunc 6
=========  ===========================================================  ======================

Rates ``y`` are annual, in decimal form (``0.1234`` = 12.34% a.a.), base 252.
VNAs (LFT updated by Selic, NTN-B updated by IPCA) are *inputs*: this library
does not ship market data.

``du`` is the number of business days between settlement (inclusive) and the
payment date (exclusive), counted with :mod:`rendafixa.calendario`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, Decimal

from .arredondamento import round_half_up, truncate
from .calendario import BASE_DU, business_days

NTNF_COUPON = round_half_up(1000 * (1.10**0.5 - 1), 5)  # 48.80885
NTNB_COUPON = round_half_up(100 * (1.06**0.5 - 1), 6)  # 2.956301


def exponent(du: int) -> float:
    """``du/252`` truncated at the 14th decimal place."""
    return truncate(du / BASE_DU, 14)


def coupon_dates(maturity: date, settlement: date) -> list[date]:
    """Semiannual payment dates (unadjusted) strictly after ``settlement``.

    Dates are generated backwards from ``maturity`` in 6-month steps. Using the
    unadjusted date is harmless: business days in ``[s, d)`` are identical to
    those in ``[s, next_business_day(d))`` because the skipped days are not
    business days.
    """
    dates = []
    y, m = maturity.year, maturity.month
    d = maturity
    while d > settlement:
        dates.append(d)
        m -= 6
        if m <= 0:
            m += 12
            y -= 1
        d = date(y, m, maturity.day)
    return sorted(dates)


@dataclass(frozen=True)
class CashFlow:
    payment_date: date | None
    du: int
    amount: float


@dataclass
class PricingResult:
    bond: str
    rate: float
    pu: float
    cotacao: float | None
    flows: list[CashFlow] = field(default_factory=list)
    present_values: list[float] = field(default_factory=list)


class Bond:
    """Base class. Subclasses define ``cash_flows`` and ``_price_from_flows``."""

    name = "bond"

    def __init__(self, maturity: date):
        self.maturity = maturity

    # -- cash flows ---------------------------------------------------------
    def cash_flows(self, settlement: date) -> list[CashFlow]:
        raise NotImplementedError

    # -- pricing ------------------------------------------------------------
    def _price_from_flows(self, flows: list[CashFlow], rate: float) -> PricingResult:
        raise NotImplementedError

    def price(self, rate: float, settlement: date) -> PricingResult:
        if settlement >= self.maturity:
            raise ValueError("settlement must be before maturity")
        return self._price_from_flows(self.cash_flows(settlement), rate)

    def raw_price(self, rate: float, settlement: date) -> float:
        """Price with no truncation/rounding (smooth; used by solvers and risk)."""
        return sum(cf.amount / (1 + rate) ** (cf.du / BASE_DU) for cf in self.cash_flows(settlement)) * self._scale()

    def _scale(self) -> float:
        return 1.0

    # -- price -> yield ------------------------------------------------------
    def yield_from_price(self, pu: float, settlement: date, tol: float = 1e-12) -> float:
        """Solve ``raw_price(y) = pu`` by bisection (price is monotone in y)."""
        lo, hi = -0.5, 5.0
        f_lo = self.raw_price(lo, settlement) - pu
        f_hi = self.raw_price(hi, settlement) - pu
        if f_lo * f_hi > 0:
            raise ValueError("price outside the solvable range")
        for _ in range(300):
            mid = (lo + hi) / 2
            f_mid = self.raw_price(mid, settlement) - pu
            if abs(f_mid) < tol or (hi - lo) < 1e-15:
                break
            if f_lo * f_mid <= 0:
                hi = mid
            else:
                lo, f_lo = mid, f_mid
        return mid

    # -- risk ---------------------------------------------------------------
    def macaulay_duration(self, rate: float, settlement: date) -> float:
        """PV-weighted average time to cash flows, in years (du/252)."""
        flows = self.cash_flows(settlement)
        pvs = [cf.amount / (1 + rate) ** (cf.du / BASE_DU) for cf in flows]
        total = sum(pvs)
        return sum(cf.du / BASE_DU * pv for cf, pv in zip(flows, pvs, strict=True)) / total

    def modified_duration(self, rate: float, settlement: date) -> float:
        """``D_mod = D_mac / (1 + y)`` (exponential compounding, base 252)."""
        return self.macaulay_duration(rate, settlement) / (1 + rate)

    def dv01(self, rate: float, settlement: date) -> float:
        """Price change (R$ per unit) for a 1 bp *decrease* in yield.

        Central difference on the un-truncated price:
        ``(P(y - 1bp) - P(y + 1bp)) / 2``.
        """
        bp = 0.0001
        return (self.raw_price(rate - bp, settlement) - self.raw_price(rate + bp, settlement)) / 2


class LTN(Bond):
    """Letra do Tesouro Nacional - zero coupon, face value R$ 1,000."""

    name = "LTN"
    FACE = 1000.0

    def cash_flows(self, settlement: date) -> list[CashFlow]:
        return [CashFlow(self.maturity, business_days(settlement, self.maturity), self.FACE)]

    def _price_from_flows(self, flows, rate):
        (cf,) = flows
        pu = truncate(cf.amount / (1 + rate) ** exponent(cf.du), 6)
        return PricingResult(self.name, rate, pu, None, flows, [pu])

    @staticmethod
    def pu_from_du(rate: float, du: int) -> float:
        return truncate(1000 / (1 + rate) ** exponent(du), 6)


class NTNF(Bond):
    """Nota do Tesouro Nacional série F - 10% p.a. coupon paid semiannually."""

    name = "NTN-F"
    FACE = 1000.0

    def cash_flows(self, settlement: date) -> list[CashFlow]:
        flows = []
        for d in coupon_dates(self.maturity, settlement):
            amount = NTNF_COUPON + (self.FACE if d == self.maturity else 0.0)
            flows.append(CashFlow(d, business_days(settlement, d), amount))
        return flows

    def _price_from_flows(self, flows, rate):
        pvs = [round_half_up(cf.amount / (1 + rate) ** exponent(cf.du), 9) for cf in flows]
        pu = truncate(sum(pvs), 6)
        return PricingResult(self.name, rate, pu, None, flows, pvs)

    @classmethod
    def pu_from_du(cls, rate: float, dus: list[int]) -> float:
        flows = [CashFlow(None, du, NTNF_COUPON) for du in dus[:-1]]
        flows.append(CashFlow(None, dus[-1], NTNF_COUPON + cls.FACE))
        return cls(date.max)._price_from_flows(flows, rate).pu


def pu_from_vna(vna: float, cotacao: float) -> float:
    """``PU = VNA * cotação / 100`` truncated at 6 dp, computed in exact decimal.

    Doing this product in binary floating point can yield e.g. 3999.9959999...
    instead of 3999.996, and truncation would then lose a whole unit in the
    last place.
    """
    value = Decimal(repr(vna)) * Decimal(repr(cotacao)) / 100
    return float(value.quantize(Decimal("0.000001"), rounding=ROUND_DOWN))


class _VNABond(Bond):
    """Bonds quoted as a percentage (cotação) of an updated nominal value."""

    def __init__(self, maturity: date, vna: float):
        super().__init__(maturity)
        self.vna = vna

    def _scale(self) -> float:
        return self.vna / 100


class LFT(_VNABond):
    """Letra Financeira do Tesouro (Tesouro Selic) - floating, VNA by Selic."""

    name = "LFT"

    def cash_flows(self, settlement: date) -> list[CashFlow]:
        return [CashFlow(self.maturity, business_days(settlement, self.maturity), 100.0)]

    def _price_from_flows(self, flows, rate):
        (cf,) = flows
        cot = truncate(100 / (1 + rate) ** exponent(cf.du), 4)
        pu = pu_from_vna(self.vna, cot)
        return PricingResult(self.name, rate, pu, cot, flows, [cot])

    @staticmethod
    def cotacao_from_du(rate: float, du: int) -> float:
        return truncate(100 / (1 + rate) ** exponent(du), 4)


class NTNB(_VNABond):
    """Nota do Tesouro Nacional série B (Tesouro IPCA+ com juros semestrais)."""

    name = "NTN-B"

    def cash_flows(self, settlement: date) -> list[CashFlow]:
        flows = []
        for d in coupon_dates(self.maturity, settlement):
            amount = NTNB_COUPON + (100.0 if d == self.maturity else 0.0)
            flows.append(CashFlow(d, business_days(settlement, d), amount))
        return flows

    def _price_from_flows(self, flows, rate):
        pvs = [round_half_up(cf.amount / (1 + rate) ** exponent(cf.du), 10) for cf in flows]
        cot = truncate(sum(pvs), 4)
        pu = pu_from_vna(self.vna, cot)
        return PricingResult(self.name, rate, pu, cot, flows, pvs)


class NTNBPrincipal(_VNABond):
    """NTN-B Principal (Tesouro IPCA+) - zero coupon, VNA by IPCA."""

    name = "NTN-B Principal"

    def cash_flows(self, settlement: date) -> list[CashFlow]:
        return [CashFlow(self.maturity, business_days(settlement, self.maturity), 100.0)]

    def _price_from_flows(self, flows, rate):
        (cf,) = flows
        cot = truncate(100 / (1 + rate) ** exponent(cf.du), 4)
        pu = pu_from_vna(self.vna, cot)
        return PricingResult(self.name, rate, pu, cot, flows, [cot])


BONDS = {"LTN": LTN, "NTN-F": NTNF, "LFT": LFT, "NTN-B": NTNB, "NTN-B-P": NTNBPrincipal}


def make_bond(kind: str, maturity: date, vna: float | None = None) -> Bond:
    """Factory used by the CLI and the Streamlit page."""
    if kind not in BONDS:
        raise ValueError(f"unknown bond {kind!r}, expected one of {', '.join(BONDS)}")
    cls = BONDS[kind]
    if issubclass(cls, _VNABond):
        if vna is None:
            raise ValueError(f"{kind} requires a VNA")
        return cls(maturity, vna)
    return cls(maturity)
