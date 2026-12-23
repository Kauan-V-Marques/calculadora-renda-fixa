# calculadora-renda-fixa

[![CI](https://github.com/Kauan-V-Marques/calculadora-renda-fixa/actions/workflows/ci.yml/badge.svg)](https://github.com/Kauan-V-Marques/calculadora-renda-fixa/actions/workflows/ci.yml)

A Brazilian fixed income toolkit in Python: business-day calendar (252-day
basis), Tesouro Direto pricing (LTN, NTN-F, LFT, NTN-B, NTN-B Principal) with
the truncation/rounding rules of ANBIMA's methodology, yield ↔ price, duration
and DV01, CDB × LCI/LCA comparison with regressive income tax and IOF, and
CDI/Selic projection — exposed as a library, a CLI and a Streamlit page.

> **No market data.** Every rate is an input. Numbers in this README and in the
> app defaults are illustrative, not real quotes.

## Objective / skill demonstrated

This project turns **financial-markets course topics** (fixed income, government bonds,
taxation of investments) into tested code, following ANBIMA's published conventions:

| Résumé item | Where it shows up |
|---|---|
| Fixed income (ANBIMA) | `titulos.py` (PU, cotação, VNA, coupons), `docs/metodologia.md` |
| Funds/investments taxation | `investimentos.py` (IR regressive table, IOF) |
| Python / pandas | library + Streamlit tables |
| Software quality | 93 pytest tests with hand-worked examples, 99% coverage, ruff, CI |

## Architecture

```mermaid
flowchart LR
    subgraph core[rendafixa package]
        CAL[calendario<br/>holidays, du, 252] --> TIT[titulos<br/>LTN · NTN-F · LFT · NTN-B]
        ARR[arredondamento<br/>truncate / round] --> TIT
        CAL --> PRJ[projecao<br/>CDI/Selic factor]
        ARR --> PRJ
        PRJ --> INV[investimentos<br/>CDB x LCI/LCA, IR, IOF]
    end
    TIT --> CLI[CLI - typer]
    INV --> CLI
    PRJ --> CLI
    TIT --> APP[Streamlit page]
    INV --> APP
    PRJ --> APP
    USER((rates typed<br/>by the user)) --> CLI
    USER --> APP
```

## Stack

Python 3.10+ · pandas · typer · Streamlit · pytest / pytest-cov · ruff · GitHub Actions

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

rendafixa --help
rendafixa feriados 2027
rendafixa dias-uteis 2027-01-04 2030-01-02
rendafixa preco NTN-F --vencimento 2031-01-01 --taxa 0.135 --liquidacao 2027-01-04
rendafixa taxa LTN --vencimento 2029-01-01 --pu 750.123456 --liquidacao 2027-01-04
rendafixa preco NTN-B --vencimento 2030-08-15 --taxa 0.075 --liquidacao 2027-01-04 --vna 4500
rendafixa comparar --valor 10000 --inicio 2027-01-04 --fim 2028-01-03 --cdi 0.12 \
    --oferta CDB:1.10 --oferta LCI:0.92 --oferta LCA:0.90 --oferta CDB:pre:0.125
rendafixa projetar --valor 10000 --inicio 2027-01-04 --fim 2028-01-03 \
    --caminho "2027-01-04:0.12,2027-06-17:0.1125"

streamlit run app/streamlit_app.py
```

Library use:

```python
from datetime import date
from rendafixa import NTNF

bond = NTNF(date(2031, 1, 1))
res = bond.price(0.135, date(2027, 1, 4))  # 13.5% a.a. (illustrative)
res.pu, bond.modified_duration(0.135, date(2027, 1, 4)), bond.dv01(0.135, date(2027, 1, 4))
```

## Results / sample output

All inputs below are illustrative.

```text
$ rendafixa preco NTN-F --vencimento 2031-01-01 --taxa 0.135 --liquidacao 2027-01-04
NTN-F venc. 2031-01-01 @ 13.5000% a.a. (liq. 2027-01-04)
PU: 902.570754
duration Macaulay (anos): 3.3407
duration modificada: 2.9434
DV01 (R$/título): 0.265661
fluxos:
  2027-07-01  du=  123  fluxo=   48.808850  vp=  45.883375181
  2028-01-01  du=  251  fluxo=   48.808850  vp=  43.025007158
  ...
  2031-01-01  du= 1000  fluxo= 1048.808850  vp= 634.539698035

$ rendafixa comparar --valor 10000 --inicio 2027-01-04 --fim 2028-01-03 --cdi 0.12 \
    --oferta CDB:1.10 --oferta LCI:0.92 --oferta LCA:0.90 --oferta CDB:pre:0.125
oferta                  bruto      IOF         IR      líquido  tx líq a.a.
LCI 92% CDI          11094.35     0.00       0.00     11094.35     10.9894%
CDB 110% CDI         11322.02     0.00     231.35     11090.67     10.9525%
LCA 90% CDI          11069.33     0.00       0.00     11069.33     10.7381%
CDB 12.50% pré       11244.74     0.00     217.82     11026.92     10.3122%
```

Reading the comparison: 364 calendar days fall in the 17.5% IR bracket, so a
CDB at 110% CDI nets ≈ 110% × 0.825 = 90.75% CDI — slightly less than an
exempt LCI at 92%.

## Conventions (summary)

| Bond | Formula | Truncation / rounding |
|---|---|---|
| LTN | `1000 / (1+y)^(du/252)` | exponent trunc 14 · PU trunc 6 |
| NTN-F | `Σ C/(1+y)^(du/252)`, C = 48.80885 | PV round 9 · PU trunc 6 |
| LFT | `VNA × [100/(1+y)^(du/252)] / 100` | cotação trunc 4 · PU trunc 6 |
| NTN-B | `VNA × [Σ c/(1+y)^(du/252)] / 100`, c = 2.956301 | PV round 10 · cotação trunc 4 · PU trunc 6 |

Full derivations with worked numbers: [`docs/metodologia.md`](docs/metodologia.md).
These rules reflect the author's reading of ANBIMA's public methodology and
should be cross-checked against official prices before any real use.

## Project structure

```text
calculadora-renda-fixa/
├── src/rendafixa/
│   ├── calendario.py       # holidays, business days, 252 basis
│   ├── arredondamento.py   # truncate / round half-up
│   ├── titulos.py          # LTN, NTN-F, LFT, NTN-B, NTN-B Principal, duration, DV01
│   ├── projecao.py         # CDI/Selic daily factors and rate paths
│   ├── investimentos.py    # CDB x LCI/LCA, IR and IOF
│   └── cli.py              # `rendafixa` command
├── app/streamlit_app.py    # interactive page
├── docs/metodologia.md     # formulas and worked examples
├── tests/                  # pytest suite
└── .github/workflows/ci.yml
```

## Tests

```bash
ruff check . && ruff format --check .
pytest --cov=rendafixa --cov-report=term-missing
```

93 tests, 99% line coverage. Test cases write the arithmetic in comments
(e.g. `1000 / 1.12² = 797.1938775… → 797.193877`), check calendar counts
against a brute-force count, round-trip price ↔ yield, compare DV01 with
`D_mod × P × 1bp`, and run the Streamlit page headless with
`streamlit.testing.AppTest`.

## License

MIT © 2026 Kauan Victor Marques

---

**Resumo (PT-BR):** biblioteca, CLI e página Streamlit para renda fixa
brasileira — calendário de dias úteis (base 252, feriados nacionais),
precificação de LTN, NTN-F, LFT e NTN-B com as regras de truncamento da
ANBIMA, taxa ↔ PU, duration e DV01, comparação CDB × LCI/LCA com IR regressivo
e IOF e projeção de CDI/Selic. Todas as taxas são entradas do usuário;
nenhum dado de mercado real é incluído.
