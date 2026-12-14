"""Compara as grades do experimento (0,5% / 1% / 2% / 5%). Uso: python scripts/relatorio_multigrade.py [--dir data] [--btc 0.5] [--usdt 20000]
Mede cada grade contra "só segurar" a carteira inicial, em USDT e em BTC, no preço atual."""
import argparse, datetime, glob, os, sys
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.db import database
from backend.engine.backtest import REGRAS_BTC
from backend.exchange.paper import PaperExchange
from backend.strategies import ESTRATEGIAS

hora = lambda ms: datetime.datetime.fromtimestamp(ms / 1000).strftime("%d/%m %H:%M")


def ler(caminho, btc0, usdt0):
    con = database.conectar(caminho)
    ex = PaperExchange.carregar(con, [REGRAS_BTC]); g = ESTRATEGIAS[con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()[0]].restaurar(ex, con, "BTCUSDT")
    p = ex.preco("BTCUSDT")
    btc, usdt = ex.saldo("BTC") + ex.saldo_preso("BTC"), ex.saldo("USDT") + ex.saldo_preso("USDT")
    ganho = (btc - btc0) * p + (usdt - usdt0)
    taxas = g.taxas_total()
    t_usdt = taxas.get("USDT", D(0)) + taxas.get("BTC", D(0)) * p
    ini = con.execute("SELECT MIN(tempo_ms) FROM events").fetchone()[0]
    fim = con.execute("SELECT valor FROM settings WHERE chave='heartbeat'").fetchone()
    return dict(esp=g.espaco, estado=g.estado, ciclos=g.ciclos_total(), preco=p, p0=g.p0, btc=btc, usdt=usdt, ganho=ganho,
                taxas=t_usdt, pend=sum(1 for n in g.niveis.values() if n.pend), ordens=con.execute("SELECT COUNT(*) FROM fills").fetchone()[0], ini=ini,
                fim=int(fim[0]) if fim else ini, minmax=con.execute(
                    "SELECT MIN(CAST(minima AS REAL)), MAX(CAST(maxima AS REAL)) FROM candles WHERE intervalo='1m' AND abertura_ms>=?",
                    (ini,)).fetchone())


def operacoes(caminho):
    con = database.conectar(caminho)
    return con.execute("SELECT f.executado_em t, o.lado, f.preco, f.quantidade, f.taxa, f.moeda_taxa FROM fills f "
                       "JOIN orders o ON o.id=f.order_id ORDER BY f.id").fetchall()


def medio(ops, lado):
    q = sum(D(o["quantidade"]) for o in ops if o["lado"] == lado)
    return (sum(D(o["preco"]) * D(o["quantidade"]) for o in ops if o["lado"] == lado) / q) if q else None


def main(pasta="data", btc0=D("0.5"), usdt0=D("20000"), detalhe=False):
    arqs = sorted(glob.glob(os.path.join(pasta, "multi_*.db")))
    if not arqs:
        print("Nenhum banco multi_*.db em", pasta); return
    r = sorted((ler(a, btc0, usdt0) for a in arqs), key=lambda x: x["ganho"], reverse=True)
    a = r[0]
    print(f"Período: {hora(min(x['ini'] for x in r))} → {hora(max(x['fim'] for x in r))}  "
          f"({(max(x['fim'] for x in r) - min(x['ini'] for x in r)) / 3600000:.1f} h)")
    mm = f"mín {a['minmax'][0]:.2f} / máx {a['minmax'][1]:.2f} no período" if a["minmax"][0] else "sem velas gravadas"
    print(f"Preço: início {a['p0']:.2f} → atual {a['preco']:.2f} ({(a['preco'] / a['p0'] - 1) * 100:+.2f}%)   {mm}")
    print(f"Carteira inicial: {btc0} BTC + {usdt0} USDT. Ganho = patrimônio final − só segurar essa carteira.\n")
    print(f"{'Grade':>6} {'Estado':<9} {'Ciclos':>6} {'Execuções':>9} {'Taxas USDT':>10} {'Pend.':>5} {'Ganho USDT':>11} {'Ganho BTC':>11} {'BTC final':>10} {'USDT final':>11}")
    for x in r:
        print(f"{x['esp'] * 100:>5.1f}% {x['estado']:<9} {x['ciclos']:>6} {x['ordens']:>9} {x['taxas']:>10.2f} {x['pend']:>5} "
              f"{x['ganho']:>+11.2f} {x['ganho'] / x['preco']:>+11.6f} {x['btc']:>10.5f} {x['usdt']:>11.2f}")
    print("\nPreço do BTC nas execuções (médio ponderado):")
    for a_ in sorted(arqs):
        ops = operacoes(a_); c, v = medio(ops, "BUY"), medio(ops, "SELL")
        nome = os.path.basename(a_)[6:-3].replace("_", ",")
        print(f"  Grade {nome}%: {sum(o['lado'] == 'BUY' for o in ops)} compras a {c:.2f} | {sum(o['lado'] == 'SELL' for o in ops)} vendas a {v:.2f}"
              if c and v else f"  Grade {nome}%: {len(ops)} execuções")
        if detalhe:
            for o in ops:
                print(f"    {hora(o['t'])} {'COMPRA' if o['lado'] == 'BUY' else 'VENDA '} {D(o['quantidade']):.5f} BTC a {D(o['preco']):.2f}"
                      f"  taxa {D(o['taxa']):.6f} {o['moeda_taxa']}")
    print(f"\nMelhor: grade de {a['esp'] * 100:.1f}% ({a['ganho']:+.2f} USDT). Pior: grade de {r[-1]['esp'] * 100:.1f}% ({r[-1]['ganho']:+.2f} USDT).")
    print("Atenção: é uma amostra só (o período acima). A melhor grade depende do mercado desse dia.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="data"); ap.add_argument("--btc", default="0.5"); ap.add_argument("--usdt", default="20000"); ap.add_argument("--operacoes", action="store_true", help="lista cada compra/venda")
    x = ap.parse_args(); main(x.dir, D(x.btc), D(x.usdt), x.operacoes)
