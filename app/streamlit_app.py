"""Streamlit page: ``streamlit run app/streamlit_app.py``.

All numbers shown are computed from the rates typed by the user. Default values
are illustrative placeholders, not market quotes.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from rendafixa import calendario, investimentos, projecao
from rendafixa.titulos import BONDS, make_bond

st.set_page_config(page_title="Calculadora de Renda Fixa", layout="wide")
st.title("Calculadora de Renda Fixa")
st.caption("Rates are user inputs. Default values are **illustrative** and do not represent real market quotes.")

tab_titulos, tab_cdb, tab_proj, tab_cal = st.tabs(["Tesouro Direto", "CDB x LCI/LCA", "Projeção CDI", "Calendário"])

with tab_titulos:
    c1, c2, c3 = st.columns(3)
    kind = c1.selectbox("Título", list(BONDS), index=0)
    settle = c2.date_input("Liquidação", value=date(2027, 1, 4))
    maturity = c3.date_input("Vencimento", value=date(2030, 1, 1))
    c4, c5 = st.columns(2)
    rate_pct = c4.number_input("Taxa (% a.a.)", value=12.0, step=0.01, format="%.4f")
    vna = c5.number_input("VNA (LFT / NTN-B)", value=4500.0, step=1.0, format="%.6f")
    try:
        bond = make_bond(kind, maturity, vna)
        res = bond.price(rate_pct / 100, settle)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("PU", f"{res.pu:,.6f}")
        m2.metric("Cotação", "-" if res.cotacao is None else f"{res.cotacao:.4f}")
        m3.metric("Duration mod.", f"{bond.modified_duration(rate_pct / 100, settle):.4f}")
        m4.metric("DV01 (R$)", f"{bond.dv01(rate_pct / 100, settle):.6f}")
        flows = pd.DataFrame(
            {
                "data": [f.payment_date for f in res.flows],
                "du": [f.du for f in res.flows],
                "fluxo": [f.amount for f in res.flows],
                "valor presente": res.present_values,
            }
        )
        st.dataframe(flows, use_container_width=True)
    except ValueError as exc:
        st.error(str(exc))

with tab_cdb:
    c1, c2, c3, c4 = st.columns(4)
    principal = c1.number_input("Valor aplicado (R$)", min_value=0.01, value=10_000.0, step=100.0)
    start = c2.date_input("Início", value=date(2027, 1, 4), key="cdb_start")
    end = c3.date_input("Resgate", value=date(2028, 1, 3), key="cdb_end")
    cdi_pct = c4.number_input("CDI assumido (% a.a.)", value=12.0, step=0.05, key="cdb_cdi")
    st.write("Ofertas (% do CDI)")
    o1, o2, o3 = st.columns(3)
    cdb = o1.number_input("CDB", value=110.0, step=1.0)
    lci = o2.number_input("LCI", value=92.0, step=1.0)
    lca = o3.number_input("LCA", value=90.0, step=1.0)
    if end > start:
        offers = [
            {"product": "CDB", "pct_cdi": cdb / 100},
            {"product": "LCI", "pct_cdi": lci / 100},
            {"product": "LCA", "pct_cdi": lca / 100},
        ]
        sims = investimentos.compare(offers, principal, start, end, cdi_pct / 100)
        df = pd.DataFrame([s.as_dict() for s in sims])[
            ["label", "gross_value", "iof", "ir", "net_value", "net_annual_rate"]
        ]
        st.dataframe(df, use_container_width=True)
        days = (end - start).days
        st.info(
            f"IR rate for {days} days: {investimentos.ir_rate(days) * 100:.1f}%. "
            f"A CDB at {cdb:.0f}% CDI equals an exempt product at "
            f"{investimentos.exempt_equivalent_pct(cdb, days):.1f}% CDI."
        )
    else:
        st.warning("Resgate deve ser posterior ao início.")

with tab_proj:
    c1, c2, c3 = st.columns(3)
    p_principal = c1.number_input("Valor (R$)", value=10_000.0, key="p_val")
    p_start = c2.date_input("Início", value=date(2027, 1, 4), key="p_start")
    p_end = c3.date_input("Fim", value=date(2028, 1, 3), key="p_end")
    path_txt = st.text_input(
        "Hypothetical rate path (date:annual rate)", value="2027-01-04:0.12,2027-06-17:0.1125,2027-12-09:0.105"
    )
    pct = st.number_input("% do índice", value=100.0) / 100
    try:
        path = [(date.fromisoformat(a.strip()), float(b)) for a, b in (x.split(":") for x in path_txt.split(","))]
        rows = projecao.accrual_schedule(p_start, p_end, path, pct)
        if rows:
            df = pd.DataFrame(
                {"data": [r.day for r in rows], "saldo": [p_principal * r.accumulated for r in rows]}
            ).set_index("data")
            st.line_chart(df)
            st.metric("Saldo bruto final", f"R$ {projecao.projetar_saldo(p_principal, p_start, p_end, path, pct):,.2f}")
    except ValueError as exc:
        st.error(f"Invalid path: {exc}")

with tab_cal:
    year = st.number_input("Ano", value=2027, step=1)
    hol = calendario.holidays_of_year(int(year))
    st.dataframe(pd.DataFrame({"data": list(hol), "feriado": list(hol.values())}), use_container_width=True)
    st.metric("Dias úteis no ano", calendario.business_days(date(int(year), 1, 1), date(int(year) + 1, 1, 1)))
