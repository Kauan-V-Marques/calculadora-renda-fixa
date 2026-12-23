"""Command line interface: ``rendafixa --help``."""

from __future__ import annotations

from datetime import date

import typer

from . import calendario, investimentos, projecao
from .titulos import BONDS, make_bond

app = typer.Typer(help="Brazilian fixed income toolkit (rates are inputs - no market data).", no_args_is_help=True)


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _parse_path(text: str) -> list[tuple[date, float]]:
    """``"2027-01-04:0.15,2027-03-18:0.1425"`` -> rate path."""
    out = []
    for item in text.split(","):
        d, r = item.split(":")
        out.append((_d(d.strip()), float(r)))
    return out


@app.command("dias-uteis")
def dias_uteis(inicio: str, fim: str) -> None:
    """Business days in [INICIO, FIM) and du/252."""
    du = calendario.business_days(_d(inicio), _d(fim))
    dc = calendario.calendar_days(_d(inicio), _d(fim))
    typer.echo(f"dias úteis: {du} | dias corridos: {dc} | du/252: {du / 252:.8f}")


@app.command()
def feriados(ano: int) -> None:
    """List the national holidays of a year."""
    for d, name in calendario.holidays_of_year(ano).items():
        typer.echo(f"{d.isoformat()}  {d.strftime('%a')}  {name}")


@app.command()
def preco(
    titulo: str = typer.Argument(..., help=f"one of {', '.join(BONDS)}"),
    vencimento: str = typer.Option(..., help="maturity date (YYYY-MM-DD)"),
    taxa: float = typer.Option(..., help="annual yield, decimal (0.1234 = 12.34%)"),
    liquidacao: str = typer.Option(..., help="settlement date (YYYY-MM-DD)"),
    vna: float | None = typer.Option(None, help="VNA for LFT / NTN-B (input)"),
) -> None:
    """Yield -> price (PU) with ANBIMA truncation rules, duration and DV01."""
    bond = make_bond(titulo.upper(), _d(vencimento), vna)
    settle = _d(liquidacao)
    res = bond.price(taxa, settle)
    typer.echo(f"{res.bond} venc. {vencimento} @ {taxa * 100:.4f}% a.a. (liq. {liquidacao})")
    if res.cotacao is not None:
        typer.echo(f"cotação: {res.cotacao:.4f}")
    typer.echo(f"PU: {res.pu:.6f}")
    typer.echo(f"duration Macaulay (anos): {bond.macaulay_duration(taxa, settle):.4f}")
    typer.echo(f"duration modificada: {bond.modified_duration(taxa, settle):.4f}")
    typer.echo(f"DV01 (R$/título): {bond.dv01(taxa, settle):.6f}")
    typer.echo("fluxos:")
    for cf, pv in zip(res.flows, res.present_values, strict=True):
        typer.echo(f"  {cf.payment_date}  du={cf.du:5d}  fluxo={cf.amount:12.6f}  vp={pv:14.9f}")


@app.command()
def taxa(
    titulo: str = typer.Argument(..., help=f"one of {', '.join(BONDS)}"),
    vencimento: str = typer.Option(...),
    pu: float = typer.Option(..., help="unit price (PU)"),
    liquidacao: str = typer.Option(...),
    vna: float | None = typer.Option(None),
) -> None:
    """Price (PU) -> yield."""
    bond = make_bond(titulo.upper(), _d(vencimento), vna)
    y = bond.yield_from_price(pu, _d(liquidacao))
    typer.echo(f"taxa: {y * 100:.4f}% a.a.")


@app.command()
def comparar(
    valor: float = typer.Option(...),
    inicio: str = typer.Option(...),
    fim: str = typer.Option(...),
    cdi: float = typer.Option(..., help="assumed constant CDI, decimal"),
    oferta: list[str] = typer.Option(..., help="PRODUTO:pct_cdi or PRODUTO:pre:taxa, e.g. CDB:1.10, LCI:0.92"),
) -> None:
    """Compare CDB / LCI / LCA offers net of IR and IOF."""
    offers = []
    for o in oferta:
        parts = o.split(":")
        if len(parts) == 3 and parts[1].lower() == "pre":
            offers.append({"product": parts[0], "pre_rate": float(parts[2])})
        else:
            offers.append({"product": parts[0], "pct_cdi": float(parts[1])})
    sims = investimentos.compare(offers, valor, _d(inicio), _d(fim), cdi)
    typer.echo(f"{'oferta':16} {'bruto':>12} {'IOF':>8} {'IR':>10} {'líquido':>12} {'tx líq a.a.':>12}")
    for s in sims:
        typer.echo(
            f"{s.label:16} {s.gross_value:12.2f} {s.iof:8.2f} {s.ir:10.2f} {s.net_value:12.2f} "
            f"{s.net_annual_rate * 100:11.4f}%"
        )


@app.command()
def projetar(
    valor: float = typer.Option(...),
    inicio: str = typer.Option(...),
    fim: str = typer.Option(...),
    cdi: float | None = typer.Option(None, help="constant annual rate"),
    caminho: str | None = typer.Option(None, help="rate path 'YYYY-MM-DD:rate,...'"),
    pct: float = typer.Option(1.0, help="share of the index, 1.0 = 100%"),
) -> None:
    """Project a balance indexed to CDI/Selic (constant rate or rate path)."""
    if caminho:
        path: projecao.RatePath | float = _parse_path(caminho)
    elif cdi is not None:
        path = cdi
    else:
        raise typer.BadParameter("give --cdi or --caminho")
    f = projecao.fator_acumulado(_d(inicio), _d(fim), path, pct)
    typer.echo(f"fator acumulado: {f:.8f}")
    typer.echo(f"saldo bruto: R$ {projecao.projetar_saldo(valor, _d(inicio), _d(fim), path, pct):,.2f}")


if __name__ == "__main__":  # pragma: no cover
    app()
