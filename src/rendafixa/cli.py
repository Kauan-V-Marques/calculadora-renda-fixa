"""Command line interface: ``rendafixa --help``."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from functools import wraps

import typer

from . import calendario, investimentos, projecao
from .titulos import BONDS, make_bond

app = typer.Typer(help="Brazilian fixed income toolkit (rates are inputs - no market data).", no_args_is_help=True)


def _usage_errors(command: Callable[..., None]) -> Callable[..., None]:
    """Show invalid input (``ValueError``) as a one-line usage error instead of a traceback."""

    @wraps(command)
    def wrapper(*args, **kwargs) -> None:
        try:
            command(*args, **kwargs)
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc

    return wrapper


def _d(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"invalid date {s!r}, expected YYYY-MM-DD") from None


def _offer(text: str) -> dict:
    """``"CDB:1.10"`` (share of the CDI) or ``"CDB:pre:0.125"`` (fixed rate) -> offer."""
    match text.split(":"):
        case [product, kind, rate] if kind.lower() == "pre":
            return {"product": product, "pre_rate": float(rate)}
        case [product, pct]:
            return {"product": product, "pct_cdi": float(pct)}
    raise ValueError(f"invalid offer {text!r}, expected PRODUTO:pct_cdi or PRODUTO:pre:taxa")


def _parse_path(text: str) -> list[tuple[date, float]]:
    """``"2027-01-04:0.15,2027-03-18:0.1425"`` -> rate path."""
    out = []
    for item in text.split(","):
        d, sep, r = item.partition(":")
        if not sep:
            raise ValueError(f"invalid rate path step {item!r}, expected YYYY-MM-DD:rate")
        out.append((_d(d.strip()), float(r)))
    return out


@app.command("dias-uteis")
@_usage_errors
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
@_usage_errors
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
@_usage_errors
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
@_usage_errors
def comparar(
    valor: float = typer.Option(...),
    inicio: str = typer.Option(...),
    fim: str = typer.Option(...),
    cdi: float = typer.Option(..., help="assumed constant CDI, decimal"),
    oferta: list[str] = typer.Option(..., help="PRODUTO:pct_cdi or PRODUTO:pre:taxa, e.g. CDB:1.10, LCI:0.92"),
) -> None:
    """Compare CDB / LCI / LCA offers net of IR and IOF."""
    offers = [_offer(o) for o in oferta]
    sims = investimentos.compare(offers, valor, _d(inicio), _d(fim), cdi)
    typer.echo(f"{'oferta':16} {'bruto':>12} {'IOF':>8} {'IR':>10} {'líquido':>12} {'tx líq a.a.':>12}")
    for s in sims:
        typer.echo(
            f"{s.label:16} {s.gross_value:12.2f} {s.iof:8.2f} {s.ir:10.2f} {s.net_value:12.2f} "
            f"{s.net_annual_rate * 100:11.4f}%"
        )


@app.command()
@_usage_errors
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
