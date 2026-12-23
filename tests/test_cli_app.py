"""CLI smoke tests and a headless run of the Streamlit page."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from rendafixa.cli import app

runner = CliRunner()


def test_cli_dias_uteis():
    r = runner.invoke(app, ["dias-uteis", "2025-01-01", "2026-01-01"])
    assert r.exit_code == 0
    assert "dias úteis: 252" in r.output


def test_cli_feriados():
    r = runner.invoke(app, ["feriados", "2026"])
    assert r.exit_code == 0
    assert "Corpus Christi" in r.output


def test_cli_preco_ltn():
    r = runner.invoke(
        app, ["preco", "LTN", "--vencimento", "2029-01-01", "--taxa", "0.13", "--liquidacao", "2027-01-04"]
    )
    assert r.exit_code == 0, r.output
    assert "PU:" in r.output and "DV01" in r.output


def test_cli_preco_ntnb_and_taxa():
    args = ["--vencimento", "2030-08-15", "--liquidacao", "2027-01-04", "--vna", "4500"]
    r = runner.invoke(app, ["preco", "NTN-B", "--taxa", "0.075", *args])
    assert r.exit_code == 0, r.output
    assert "cotação" in r.output
    pu = float(next(line for line in r.output.splitlines() if line.startswith("PU:")).split()[1])
    r2 = runner.invoke(app, ["taxa", "NTN-B", "--pu", str(pu), *args])
    assert r2.exit_code == 0
    assert "7.50" in r2.output


def test_cli_comparar():
    r = runner.invoke(
        app,
        ["comparar", "--valor", "10000", "--inicio", "2027-01-04", "--fim", "2028-01-03", "--cdi", "0.12",
         "--oferta", "CDB:1.10", "--oferta", "LCI:0.92", "--oferta", "CDB:pre:0.125"],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "LCI 92% CDI" in r.output


def test_cli_projetar_path():
    r = runner.invoke(
        app,
        ["projetar", "--valor", "1000", "--inicio", "2027-01-04", "--fim", "2027-01-08",
         "--caminho", "2027-01-04:0.12,2027-01-06:0.15"],
    )  # fmt: skip
    assert r.exit_code == 0, r.output
    assert "1.00201066" in r.output


def test_cli_projetar_requires_rate():
    r = runner.invoke(app, ["projetar", "--valor", "1000", "--inicio", "2027-01-04", "--fim", "2027-01-08"])
    assert r.exit_code != 0


PERIOD = ["--inicio", "2027-01-04", "--fim", "2028-01-03"]


@pytest.mark.parametrize(
    "args",
    [
        ["dias-uteis", "2027-13-01", "2027-12-01"],
        ["preco", "XYZ", "--vencimento", "2029-01-01", "--taxa", "0.13", "--liquidacao", "2027-01-04"],
        ["preco", "LFT", "--vencimento", "2029-03-01", "--taxa", "0.001", "--liquidacao", "2027-01-04"],
        ["taxa", "LTN", "--vencimento", "2029-01-01", "--pu", "1000000", "--liquidacao", "2027-01-04"],
        ["comparar", "--valor", "1000", *PERIOD, "--cdi", "0.12", "--oferta", "CDB"],
        ["comparar", "--valor", "0", *PERIOD, "--cdi", "0.12", "--oferta", "CDB:1.10"],
        ["projetar", "--valor", "1000", *PERIOD, "--caminho", "2027-01-04"],
    ],
    ids=["date", "bond", "missing-vna", "price", "offer", "principal", "path"],
)
def test_cli_reports_invalid_input_without_traceback(args):
    r = runner.invoke(app, args)
    assert r.exit_code == 2, r.output
    assert isinstance(r.exception, SystemExit)


def test_streamlit_page_runs_headless():
    from streamlit.testing.v1 import AppTest

    page = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"
    at = AppTest.from_file(str(page), default_timeout=60).run()
    assert not at.exception
    assert at.title[0].value == "Calculadora de Renda Fixa"
    assert len(at.metric) >= 4
