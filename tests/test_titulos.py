"""Bond pricing tests with the arithmetic written out.

Notation: y = annual yield (decimal), du = business days, f = du/252 (trunc 14).
"""

from datetime import date

import pytest

from rendafixa.arredondamento import round_half_up, truncate, truncate_product
from rendafixa.calendario import business_days
from rendafixa.titulos import (
    LFT,
    LTN,
    NTNB,
    NTNB_COUPON,
    NTNF,
    NTNF_COUPON,
    NTNBPrincipal,
    coupon_dates,
    exponent,
    make_bond,
    pu_from_vna,
)

SETTLE = date(2026, 12, 23)


# --- rounding helpers -------------------------------------------------------
def test_truncate_vs_round():
    assert truncate(1.23456789, 4) == 1.2345
    assert round_half_up(1.23455, 4) == 1.2346
    assert truncate(0.29, 2) == 0.29  # no binary-float surprise
    assert truncate(-1.239, 2) == -1.23


def test_truncate_product_is_exact_decimal():
    # float: 3.0 * 0.15 = 0.44999999999999996 -> naive truncation gives 0.44
    assert truncate_product(3.0, 0.15, 2) == 0.45
    assert truncate_product(1000.0, 1.0002, 2) == 1000.2
    assert truncate_product(12.26, 0.225, 2) == 2.75  # 2.7585 is still truncated


def test_exponent_truncated_at_14_decimals():
    # 1/252 = 0.003968253968253968... -> 0.00396825396825
    assert exponent(1) == 0.00396825396825
    assert exponent(252) == 1.0


# --- constants --------------------------------------------------------------
def test_coupon_constants():
    # NTN-F: 1000 * (1.10 ** 0.5 - 1) = 48.808848... -> rounded at 5 dp = 48.80885
    assert NTNF_COUPON == 48.80885
    # NTN-B: 100 * (1.06 ** 0.5 - 1) = 2.9563014... -> rounded at 6 dp = 2.956301
    assert NTNB_COUPON == 2.956301


# --- LTN ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "y, du, expected",
    [
        # 1000 / 1.10 ** 1 = 909.0909090... -> trunc 6 = 909.090909
        (0.10, 252, 909.090909),
        # 1000 / 1.12 ** 2 = 1000 / 1.2544 = 797.1938775... -> 797.193877
        (0.12, 504, 797.193877),
        # 1000 / 1.135 ** 0.5 = 1000 / 1.0653638... = 938.6465087... -> 938.646508
        (0.135, 126, 938.646508),
        # du = 0 -> face value
        (0.15, 0, 1000.0),
    ],
)
def test_ltn_hand_checked(y, du, expected):
    assert LTN.pu_from_du(y, du) == expected


def test_ltn_with_calendar():
    bond = LTN(date(2028, 1, 1))
    res = bond.price(0.13, SETTLE)
    du = business_days(SETTLE, date(2028, 1, 1))
    assert res.flows[0].du == du
    assert res.pu == truncate(1000 / 1.13 ** exponent(du), 6)


def test_ltn_price_yield_roundtrip():
    bond = LTN(date(2029, 1, 1))
    pu = bond.raw_price(0.1234, SETTLE)
    assert bond.yield_from_price(pu, SETTLE) == pytest.approx(0.1234, abs=1e-10)


def test_ltn_price_decreases_with_yield():
    bond = LTN(date(2030, 1, 1))
    assert bond.price(0.10, SETTLE).pu > bond.price(0.11, SETTLE).pu


def test_settlement_on_or_after_maturity_rejected():
    with pytest.raises(ValueError):
        LTN(date(2027, 1, 1)).price(0.1, date(2027, 1, 1))


# --- NTN-F --------------------------------------------------------------------
def test_ntnf_two_flows_hand_checked():
    # Flows at du=126 (coupon) and du=252 (coupon + principal), y = 12%:
    #   PV1 = 48.80885 / 1.12 ** 0.5 = 48.80885 / 1.0583005244 = 46.120039...
    #   PV2 = 1048.80885 / 1.12            = 936.436473...
    #   PU  = 982.556512... (each PV rounded at 9 dp, sum truncated at 6 dp)
    pv1 = round_half_up(48.80885 / 1.12**0.5, 9)
    pv2 = round_half_up(1048.80885 / 1.12, 9)
    assert pv1 == pytest.approx(46.1200, abs=1e-4)
    assert pv2 == pytest.approx(936.4365, abs=1e-4)
    assert NTNF.pu_from_du(0.12, [126, 252]) == truncate(pv1 + pv2, 6)
    assert NTNF.pu_from_du(0.12, [126, 252]) == pytest.approx(982.5565, abs=1e-4)


def test_ntnf_at_coupon_rate_is_close_to_par():
    # With y = 10% and exactly 126 du between flows the bond prices at par
    # (up to coupon rounding): sum C/(1.1)^(k/2) + 1000/(1.1)^(n/2) = 1000.
    pu = NTNF.pu_from_du(0.10, [126, 252, 378, 504])
    assert pu == pytest.approx(1000.0, abs=1e-3)


def test_ntnf_coupon_schedule():
    dates = coupon_dates(date(2029, 1, 1), SETTLE)
    assert dates == [date(2027, 1, 1), date(2027, 7, 1), date(2028, 1, 1), date(2028, 7, 1), date(2029, 1, 1)]
    flows = NTNF(date(2029, 1, 1)).cash_flows(SETTLE)
    assert flows[-1].amount == pytest.approx(1048.80885)
    assert all(f.amount == NTNF_COUPON for f in flows[:-1])


def test_ntnf_roundtrip_and_risk():
    bond = NTNF(date(2031, 1, 1))
    y = 0.135
    pu = bond.raw_price(y, SETTLE)
    assert bond.yield_from_price(pu, SETTLE) == pytest.approx(y, abs=1e-10)
    mac = bond.macaulay_duration(y, SETTLE)
    years_to_maturity = business_days(SETTLE, date(2031, 1, 1)) / 252
    assert 0 < mac < years_to_maturity  # coupons pull duration below maturity
    # DV01 ~ D_mod * P * 0.0001
    assert bond.dv01(y, SETTLE) == pytest.approx(bond.modified_duration(y, SETTLE) * pu * 1e-4, rel=1e-4)


# --- LFT ------------------------------------------------------------------------
def test_lft_hand_checked():
    # cot = 100 / 1.001 ** 2 = 100 / 1.002001 = 99.800299... -> trunc 4 = 99.8002
    assert LFT.cotacao_from_du(0.001, 504) == 99.8002
    # Negative spread (premium): 100 / 0.9995 ** 1 = 100.050025... -> 100.0500
    assert LFT.cotacao_from_du(-0.0005, 252) == 100.05


def test_lft_pu_is_vna_times_cotacao():
    vna = 17000.123456  # illustrative VNA, not a published value
    bond = LFT(date(2029, 3, 1), vna)
    res = bond.price(0.001, SETTLE)
    assert res.pu == pu_from_vna(vna, res.cotacao)


def test_lft_zero_spread_prices_at_vna():
    res = LFT(date(2029, 3, 1), 15000.0).price(0.0, SETTLE)
    assert res.cotacao == 100.0
    assert res.pu == 15000.0


# --- NTN-B ----------------------------------------------------------------------
def test_ntnb_one_flow_hand_checked():
    # Last semester only: flow 102.956301 at du=126, y = 6%:
    #   cot = 102.956301 / 1.06 ** 0.5 = 102.956301 / 1.0295630140 = 100.0000003...
    #   -> trunc 4 = 100.0000 ; with VNA 4000 -> PU = 4000.000000
    bond = NTNB(date(2027, 5, 15), 4000.0)
    flows = bond.cash_flows(date(2026, 11, 16))
    assert len(flows) == 1
    res = bond._price_from_flows([type(flows[0])(None, 126, 102.956301)], 0.06)
    assert res.present_values[0] == pytest.approx(99.9999996, abs=1e-7)
    assert res.cotacao == 99.9999
    assert res.pu == 3999.996


def test_ntnb_coupon_dates_for_august_maturity():
    dates = coupon_dates(date(2030, 8, 15), SETTLE)
    assert dates[0] == date(2027, 2, 15)
    assert dates[-1] == date(2030, 8, 15)
    assert len(dates) == 8


def test_ntnb_price_and_cotacao_consistency():
    bond = NTNB(date(2030, 8, 15), 4500.0)
    res = bond.price(0.075, SETTLE)
    assert res.cotacao == truncate(sum(res.present_values), 4)
    assert res.pu == pu_from_vna(4500.0, res.cotacao)
    assert res.cotacao < 100  # yield above the 6% coupon -> discount


def test_ntnb_principal():
    bond = NTNBPrincipal(date(2035, 5, 15), 4500.0)
    res = bond.price(0.07, SETTLE)
    du = res.flows[0].du
    assert res.cotacao == truncate(100 / 1.07 ** exponent(du), 4)
    # zero coupon: Macaulay duration equals time to maturity
    assert bond.macaulay_duration(0.07, SETTLE) == pytest.approx(du / 252)


# --- factory ------------------------------------------------------------------
def test_factory():
    assert isinstance(make_bond("LTN", date(2030, 1, 1)), LTN)
    assert isinstance(make_bond("NTN-B", date(2030, 8, 15), 4000.0), NTNB)
    with pytest.raises(ValueError):
        make_bond("LFT", date(2030, 3, 1))


def test_yield_solver_out_of_range():
    with pytest.raises(ValueError):
        LTN(date(2030, 1, 1)).yield_from_price(1e6, SETTLE)


def test_pu_from_vna_is_exact_decimal():
    # float: 4000 * 99.9999 / 100 = 3999.9959999999996 -> naive trunc gives 3999.995999
    assert pu_from_vna(4000.0, 99.9999) == 3999.996
    assert pu_from_vna(1234.567891, 98.7654) == 1219.325915  # 1219.3259158177... truncated
