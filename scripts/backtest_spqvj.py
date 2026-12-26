"""SPQVJ x Conservador nos 5 períodos do backtest (velas de 1 h, taxa 0,1%, sem reiniciar depois de parar).
Uso: python scripts/backtest_spqvj.py  (precisa de data/btcusdt_1h.json, criado por backtest_periodos.py)"""
import os, sys
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backtest_periodos import PERIODOS, carregar, ms
from backend.engine import backtest
from backend.strategies.conservador import Conservador
from backend.strategies.spqvj import Spqvj

todas = carregar()
print(f"{'Período':<24}{'Grade':>6} {'Estratégia':<12}{'vs segurar capital (BTC)':>25}{'vs tudo em BTC':>16}{'Ciclos':>7}{'BTC final':>10}  Terminou")
for nome, ini, fim in PERIODOS:
    velas = [v for v in todas if ms(ini) <= v.abertura_ms < ms(fim) + 86_400_000]
    usdt = (D("0.3") * velas[0].abertura).quantize(D(1))
    for esp in (D("0.01"), D("0.05")):
        for cls in (Conservador, Spqvj):
            r = backtest.rodar(velas, D("0.3"), usdt, classe=cls, espaco=esp)
            print(f"{nome:<24}{esp * 100:>5.0f}% {cls.__name__:<12}{r['ganho_vs_segurar_em_moeda']:>+25.4f}{r['ganho_vs_tudo_em_moeda']:>+16.4f}"
                  f"{r['ciclos']:>7}{r['moeda_final']:>10.4f}  {r['estado_final']}")
