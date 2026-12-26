"""Backtest em vários períodos (velas de 1 h, grade de 1%). Uso: python scripts/backtest_periodos.py
Lê data/btcusdt_1h.json (criado na primeira vez, baixado da Binance) e escreve RESULTADOS_BACKTEST.md."""
import datetime, json, os, sys
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.engine import backtest
from backend.market import feed
from backend.market.candles import Vela

ARQ = "data/btcusdt_1h.json"      # só os períodos abaixo
PERIODOS = [  # (nome, início, fim)
    ("Alta forte (extremo)", "2020-04-01", "2021-03-31"),
    ("Alta moderada", "2023-01-01", "2024-03-31"),
    ("Queda (extremo)", "2017-12-17", "2018-12-16"),
    ("Queda (bear 2022)", "2021-11-01", "2022-12-31"),
    ("Lateral", "2025-01-15", "2026-01-14"),
]


def ms(dia): return int(datetime.datetime.fromisoformat(dia).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)


def parou(r):
    return "" if r["parou_em_ms"] is None else " em " + datetime.datetime.fromtimestamp(
        r["parou_em_ms"] / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")


def carregar():
    if not os.path.exists(ARQ):
        v = [x for _, ini, fim in PERIODOS for x in feed.baixar_periodo("BTCUSDT", "1h", ms(ini), ms(fim) + 86_399_999)]
        os.makedirs("data", exist_ok=True)
        json.dump([[x.abertura_ms, str(x.abertura), str(x.maxima), str(x.minima), str(x.fechamento)] for x in v], open(ARQ, "w"))
    return [Vela("BTCUSDT", "1h", int(a), D(o), D(h), D(l), D(c), D(0), True) for a, o, h, l, c in json.load(open(ARQ))]


def main():
    todas, linhas = carregar(), []
    for nome, ini, fim in PERIODOS:
        velas = [v for v in todas if ms(ini) <= v.abertura_ms < ms(fim) + 86_400_000]
        usdt = (D("0.3") * velas[0].abertura).quantize(D(1))
        for taxa in (D("0.001"), D("0")):
            for pol in ("parar", "reiniciar"):
                r = backtest.rodar(velas, D("0.3"), usdt, taxa=taxa, espaco=D("0.01"), apos_sl=pol, apos_sg=pol)
                linhas.append((nome, ini, fim, taxa, pol, r))
    out = ["# Resultados do backtest (velas de 1 h, BTC/USDT, 0,3 BTC + USDT = 0,3 × preço inicial, grade 1%)", "",
           "Ganho = patrimônio final − o que teria só segurando, **em BTC**, medido até o FIM do período (se o robô parou antes, segura o que tem). Reinícios não zeram nada.",
           "'Segurar capital' = 0,3 BTC + USDT parado (numa alta enorme o USDT parado perde muito em BTC). 'Tudo em BTC' = comprar BTC com o USDT no 1º dia e segurar: a comparação mais dura.",
           "Velas de 1 h ainda escondem o que acontece dentro da hora (vários degraus de 1% podem caber numa vela): os ciclos reais seriam outros.",
           "Com 1%, o Stop-Loss fica a cerca de 4% do início: em \"parar\", o teste costuma terminar cedo.",
           "**Leia a coluna 'Terminou':** quando a grade para nos primeiros dias, o ganho do período mede sobretudo a carteira que sobrou parada, não a grade.", "",
           "| Período | Taxa | Após SL/SG | Preço ini → fim | Ganho vs segurar capital (BTC) | Ganho vs tudo em BTC | Ciclos | Reinícios | Taxas pagas | Pior queda (em BTC) | Pior queda (em USDT) | Terminou |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for nome, ini, fim, taxa, pol, r in linhas:
        tx = ", ".join(f"{v:.5f} {m}" if m == "BTC" else f"{v:.0f} {m}" for m, v in r["taxas"].items()) or "0"
        out.append(f"| {nome} ({ini} → {fim}) | {taxa*100:.2f}% | {pol} | {r['preco_inicial']:.0f} → {r['preco_final']:.0f} | "
                   f"{r['ganho_vs_segurar_em_moeda']:+.4f} | {r['ganho_vs_tudo_em_moeda']:+.4f} | {r['ciclos']} | {r['reinicios']} | {tx} | {r['pior_queda_pct']:.1f}% | {r['pior_queda_usdt_pct']:.1f}% | {r['estado_final']}{parou(r)} |")
    open("RESULTADOS_BACKTEST.md", "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
