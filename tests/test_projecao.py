"""CDI / Selic projection tests."""

from datetime import date

import pytest

from rendafixa.projecao import (
    accrual_schedule,
    annual_from_daily,
    daily_rate,
    fator_acumulado,
    fator_constante,
    projetar_saldo,
    rate_on,
    taxa_anual_equivalente,
)


@pytest.mark.parametrize(
    "annual, expected",
    [
        # 1.10 ** (1/252) - 1 = 0.000378281... -> 0.00037829 (8 dp)
        (0.10, 0.00037829),
        # 1.12 ** (1/252) - 1 = 0.000449821... -> 0.00044982
        (0.12, 0.00044982),
        # 1.15 ** (1/252) - 1 = 0.000554755... -> 0.00055476
        (0.15, 0.00055476),
    ],
)
def test_daily_rate(annual, expected):
    assert daily_rate(annual) == expected


def test_annual_from_daily_roundtrip_is_close():
    assert annual_from_daily(daily_rate(0.12)) == pytest.approx(0.12, abs=1e-5)


def test_constant_factor_one_year():
    # (1.00044982) ** 252 = 1.1200005... -> the 8-dp daily rounding adds ~0.5e-6
    assert fator_constante(0.12, 252) == pytest.approx(1.12, abs=1e-6)
    # 110% CDI: (1 + 0.00044982 * 1.1) ** 252
    assert fator_constante(0.12, 252, 1.10) == pytest.approx((1 + 0.00044982 * 1.1) ** 252, abs=1e-8)


def test_rate_path_hand_checked():
    # Mon 04/01/2027 .. Thu 07/01/2027 (4 business days); rate 12% until 05/01,
    # 15% from 06/01: factor = 1.00044982 ** 2 * 1.00055476 ** 2 = 1.0020107...
    path = [(date(2027, 1, 4), 0.12), (date(2027, 1, 6), 0.15)]
    f = fator_acumulado(date(2027, 1, 4), date(2027, 1, 8), path)
    assert f == pytest.approx(1.00044982**2 * 1.00055476**2, abs=1e-8)
    assert f == 1.00201066


def test_schedule_skips_non_business_days():
    rows = accrual_schedule(date(2026, 12, 24), date(2026, 12, 29), 0.12)
    # 24 (Thu) counts, 25 (Christmas), 26-27 (weekend) skipped, 28 (Mon) counts
    assert [r.day for r in rows] == [date(2026, 12, 24), date(2026, 12, 28)]


def test_path_matches_constant_when_flat():
    s, e = date(2027, 1, 4), date(2027, 7, 1)
    assert fator_acumulado(s, e, [(s, 0.12)]) == fator_acumulado(s, e, 0.12)


def test_rate_on_errors_before_path_start():
    with pytest.raises(ValueError):
        rate_on([(date(2027, 1, 4), 0.12)], date(2027, 1, 1))


def test_equivalent_annual_rate():
    # 100% of the index ~ the index itself
    assert taxa_anual_equivalente(0.12, 1.0) == pytest.approx(0.12, abs=1e-5)
    assert taxa_anual_equivalente(0.12, 1.1) > 0.132


def test_projected_balance():
    s, e = date(2027, 1, 4), date(2027, 1, 8)
    assert projetar_saldo(10_000, s, e, 0.12) == pytest.approx(10_000 * 1.00044982**4, abs=0.01)
    assert fator_acumulado(s, s, 0.12) == 1.0
