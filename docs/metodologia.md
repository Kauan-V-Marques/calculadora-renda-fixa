# Methodology

This document describes, formula by formula, what the library computes and
which truncation/rounding rule it applies at each step. The conventions follow
the public pricing methodology that ANBIMA publishes for federal government
bonds (*Metodologia de Precificação de Títulos Públicos Federais*) as the author
understands it. **They have not been checked against official prices in this
environment**: before using the numbers for anything real, compare a few PUs
with ANBIMA's or Tesouro Direto's published values for the same date and rate.

## 1. Business days (`calendario.py`)

* National holidays: 01/01, 21/04, 01/05, 07/09, 12/10, 02/11, 15/11, 20/11
  (from 2024), 25/12, plus Carnival Monday/Tuesday (Easter − 48/−47), Good
  Friday (Easter − 2) and Corpus Christi (Easter + 60). Easter uses the
  Meeus/Jones/Butcher algorithm.
* `du(start, end)` counts business days in `[start, end)`.
* Base: 252 business days per year.

Worked example – the 2025 calendar has 261 weekdays; 9 holidays fall on
weekdays (01/01, 03/03, 04/03, 18/04, 21/04, 01/05, 19/06, 20/11, 25/12), so
`du(2025-01-01, 2026-01-01) = 252`.

## 2. Rounding helpers (`arredondamento.py`)

| helper | rule |
|---|---|
| `truncate(x, n)` | drop digits after the *n*-th decimal (towards zero) |
| `round_half_up(x, n)` | round half away from zero |

Floats go through `repr` → `Decimal`, so `truncate(0.29, 2) == 0.29`.
`PU = VNA × cotação / 100` is computed directly in `Decimal`, because the
binary product `4000 × 99.9999 / 100` is `3999.99599999…` and a naive
truncation would return `3999.995999` instead of `3999.996000`. The same applies to
cents: gross value, IOF and IR use `truncate_product`, which multiplies in `Decimal`.

## 3. Bonds (`titulos.py`)

Common exponent: `f = du / 252`, truncated at 14 decimals.

### LTN (Tesouro Prefixado)

```
PU = 1000 / (1 + y)^f            -> truncated at 6 decimals
```

Example: `y = 12%`, `du = 504` → `1000 / 1.2544 = 797.1938775…` → **797.193877**.

### NTN-F (Tesouro Prefixado com Juros Semestrais)

Coupon: `1000 × (1.10^0.5 − 1) = 48.808848…` → rounded at 5 dp = **48.80885**.

```
PV_i = C_i / (1 + y)^f_i          -> rounded at 9 decimals
PU   = Σ PV_i                     -> truncated at 6 decimals
```

Example with two flows (du = 126, 252) and `y = 12%`:

```
PV1 = 48.80885   / 1.12^0.5 =  46.120039…
PV2 = 1048.80885 / 1.12     = 936.436473…
PU  = 982.5565…
```

### LFT (Tesouro Selic)

```
cotação = 100 / (1 + y)^f         -> truncated at 4 decimals
PU      = VNA × cotação / 100     -> truncated at 6 decimals
```

`y` is the spread over Selic (often close to zero). Example: `y = 0.10%`,
`du = 504` → `100 / 1.002001 = 99.80029…` → **99.8002**.

### NTN-B (Tesouro IPCA+ com Juros Semestrais)

Coupon: `100 × (1.06^0.5 − 1) = 2.9563014…` → rounded at 6 dp = **2.956301**.

```
PV_i    = c_i / (1 + y)^f_i       -> rounded at 10 decimals
cotação = Σ PV_i                  -> truncated at 4 decimals
PU      = VNA × cotação / 100     -> truncated at 6 decimals
```

Example (last semester, du = 126, `y = 6%`): `102.956301 / 1.0295630141 =
99.9999996…` → cotação **99.9999** (the coupon was rounded *down*, so the PV
is slightly below 100 and truncation keeps it there). With VNA 4000 → PU
**3999.996000**.

### NTN-B Principal (Tesouro IPCA+)

Same as LFT, with VNA updated by IPCA.

### Payment dates

Semiannual dates are generated backwards from maturity (NTN-F: 01/01 and
01/07; NTN-B: 15/02–15/08 or 15/05–15/11 depending on maturity). The
unadjusted date is used for the du count; adjusting a holiday payment date to
the next business day gives the same du because the skipped days are not
business days.

### Yield from price

`raw_price(y)` (no truncation) is monotone decreasing in `y`; it is solved by
bisection on `[-50%, 500%]` to `|Δprice| < 1e-12`.

### Risk

* Macaulay duration: `D = Σ (f_i × PV_i) / Σ PV_i` (years, base 252).
* Modified duration: `D_mod = D / (1 + y)`.
* DV01: `(P(y − 1bp) − P(y + 1bp)) / 2` on the un-truncated price
  (R$ per bond). For small moves `DV01 ≈ D_mod × P × 0.0001`, which the tests
  check.

## 4. CDI / Selic projection (`projecao.py`)

```
TD      = (1 + r)^(1/252) − 1       -> rounded at 8 decimals
fator_d = 1 + TD × p                (p = share of the index, 1.10 = 110%)
fator   = Π fator_d                 -> truncated at 8 decimals
```

A rate path is a list of `(date, annual rate)` steps – for example a
*hypothetical* Copom scenario typed by the user.

Example: 4 business days, 12% for two days then 15% for two days:
`1.00044982² × 1.00055476² = 1.00201066`.

## 5. CDB × LCI/LCA (`investimentos.py`)

1. Gross value = `principal × fator`, truncated at cents.
2. IOF (redemption before day 30) = income × IOF table rate, truncated.
3. IR = (income − IOF) × regressive rate (22.5% / 20% / 17.5% / 15% for
   ≤180 / ≤360 / ≤720 / >720 calendar days), truncated.
4. LCI/LCA: exempt from IR for individuals (IOF not applied here; minimum
   holding periods are not enforced).

Worked example (10 days, 12% pre, R$ 10,000): gross 10,036.04; IOF 66% of
36.04 = 23.78; IR 22.5% of 12.26 = 2.75; net income **9.51**.

Rule of thumb implemented in `exempt_equivalent_pct`: an exempt product pays
the same as a taxable one when `pct_exempt = pct_taxable × (1 − IR)`.
