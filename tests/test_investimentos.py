"""CDB / LCI / LCA, IR and IOF tests. Rates are illustrative inputs."""

from datetime import date

import pytest

from rendafixa.investimentos import (
    compare,
    exempt_equivalent_pct,
    iof_rate,
    ir_rate,
    simulate,
    taxable_equivalent_pct,
)


@pytest.mark.parametrize(
    "days, rate",
    [(1, 0.225), (180, 0.225), (181, 0.20), (360, 0.20), (361, 0.175), (720, 0.175), (721, 0.15), (3000, 0.15)],
)
def test_ir_table_boundaries(days, rate):
    assert ir_rate(days) == rate


@pytest.mark.parametrize("days, rate", [(1, 0.96), (2, 0.93), (10, 0.66), (15, 0.50), (29, 0.03), (30, 0.0), (90, 0.0)])
def test_iof_table(days, rate):
    assert iof_rate(days) == rate


def test_iof_table_is_monotone():
    rates = [iof_rate(d) for d in range(1, 31)]
    assert rates == sorted(rates, reverse=True)


def test_short_pre_fixed_cdb_with_iof_hand_checked():
    # 04/01/2027 -> 14/01/2027: 10 calendar days, 8 business days, 12% a.a. pre.
    # factor = 1.12 ** (8/252) = 1.0036042...    -> gross = 10036.04, income 36.04
    # IOF (day 10 = 66%) = 36.04 * 0.66 = 23.7864 -> 23.78 (truncated)
    # IR (22.5%) on 36.04 - 23.78 = 12.26 -> 2.7585 -> 2.75
    # net income = 36.04 - 23.78 - 2.75 = 9.51
    s = simulate("CDB", 10_000, date(2027, 1, 4), date(2027, 1, 14), pre_rate=0.12)
    assert (s.calendar_days, s.business_days) == (10, 8)
    assert s.gross_value == 10036.04
    assert s.iof == 23.78
    assert s.ir == 2.75
    assert s.net_income == 9.51


def test_ir_does_not_lose_a_cent_to_binary_floats():
    # 27,800 at 12% pre for 251 business days -> income 3,322.00; IR 17.5% = 581.35 exactly
    # (the float product is 581.3499999... and used to be truncated to 581.34)
    s = simulate("CDB", 27_800, date(2027, 1, 4), date(2028, 1, 3), pre_rate=0.12)
    assert s.gross_income == 3322.0
    assert s.ir == 581.35


def test_cdb_vs_lci_one_year():
    # Constant CDI 12%: TD = 1.12**(1/252) - 1 = 0.00044982 (8 dp)
    # CDB 110%: factor = (1 + 0.00044982*1.10) ** 251 ; IR 17.5% (364 days > 360)
    # LCI 92% : factor = (1 + 0.00044982*0.92) ** 251 ; exempt
    start, end = date(2027, 1, 4), date(2028, 1, 3)
    cdb = simulate("CDB", 10_000, start, end, cdi=0.12, pct_cdi=1.10)
    lci = simulate("LCI", 10_000, start, end, cdi=0.12, pct_cdi=0.92)
    assert cdb.business_days == 251
    assert cdb.gross_value == pytest.approx(10_000 * (1 + 0.00044982 * 1.10) ** 251, abs=0.01)
    assert cdb.ir == pytest.approx(cdb.gross_income * 0.175, abs=0.01)
    assert lci.ir == 0 and lci.iof == 0
    # 110% * (1 - 17.5%) = 90.75% < 92% -> the LCI wins
    assert lci.net_value > cdb.net_value


def test_equivalence_helpers():
    assert exempt_equivalent_pct(1.10, 364) == pytest.approx(0.9075)  # 1.10 * 0.825
    assert exempt_equivalent_pct(1.10, 100) == pytest.approx(0.8525)  # 1.10 * 0.775
    assert taxable_equivalent_pct(0.90, 800) == pytest.approx(0.90 / 0.85)


def test_compare_sorted_best_first():
    offers = [
        {"product": "CDB", "pct_cdi": 1.00},
        {"product": "LCA", "pct_cdi": 0.95},
        {"product": "CDB", "pre_rate": 0.13, "label": "CDB pré"},
    ]
    sims = compare(offers, 5_000, date(2027, 1, 4), date(2029, 1, 4), 0.12)
    values = [s.net_value for s in sims]
    assert values == sorted(values, reverse=True)
    assert {s.label for s in sims} == {"CDB 100% CDI", "LCA 95% CDI", "CDB pré"}


def test_invalid_inputs():
    with pytest.raises(ValueError):
        simulate("POUPANCA", 1000, date(2027, 1, 4), date(2027, 6, 4), pre_rate=0.1)
    with pytest.raises(ValueError):
        simulate("CDB", 1000, date(2027, 1, 4), date(2027, 1, 4), pre_rate=0.1)
    with pytest.raises(ValueError):
        simulate("CDB", 1000, date(2027, 1, 4), date(2027, 6, 4))
