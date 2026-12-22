"""Relatório da simulação ao vivo. Uso: python scripts/relatorio_simulacao.py [--db caminho]  (padrão: data/assistente.db, o da simulação)"""
import argparse, os, sys, datetime
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.db import database
from backend.engine.backtest import REGRAS_BTC
from backend.exchange.paper import PaperExchange
from backend.strategies import ESTRATEGIAS

a = argparse.ArgumentParser(); a.add_argument("--db", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data/assistente.db")); db = a.parse_args().db
con = database.conectar(db)
ex = PaperExchange.carregar(con, [REGRAS_BTC]); g = ESTRATEGIAS[con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()[0]].restaurar(ex, con, "BTCUSDT")
t = lambda ms: datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M")
ev = con.execute("SELECT tempo_ms, nivel, tipo, mensagem FROM events ORDER BY id").fetchall()
ini = ev[0]["tempo_ms"]; fim = int(con.execute("SELECT valor FROM settings WHERE chave='heartbeat'").fetchone()[0] or 0) \
    if con.execute("SELECT 1 FROM settings WHERE chave='heartbeat'").fetchone() else ev[-1]["tempo_ms"]
cont = lambda tipo: sum(1 for e in ev if e["tipo"] == tipo)
velas = con.execute("SELECT abertura_ms FROM candles WHERE simbolo='BTCUSDT' AND intervalo='1m' ORDER BY abertura_ms").fetchall()
buracos = sum(1 for x, y in zip(velas, velas[1:]) if y[0] - x[0] > 60000)
preco = ex.preco("BTCUSDT")
ult_vela = velas[-1][0] if velas else 0
dif_min = (fim - ult_vela) / 60000
print(f"Última vela de 1m gravada vs último sinal de vida do robô: {dif_min:.1f} min -> {'OK' if dif_min < 2 else 'ATENÇÃO: o feed parou de gravar'}")
print(f"Período: {t(ini)} → {t(fim)}  ({(fim - ini) / 3600000:.1f} h)   estado: {g.estado}")
print(f"Retomadas após queda/desligamento: {cont('robo_retomado')} | reconexões do feed: {cont('feed_reconectou')} | "
      f"períodos sem dados: {cont('feed_sem_dados')}")
print(f"Velas de 1m gravadas: {len(velas)} (buracos na sequência: {buracos})")
r = g.resumo(preco)
print(f"Preço atual {preco}: ciclos totais {r['total']['ciclos']}, operações {r['total']['operacoes']}, "
      f"taxas {dict(r['total']['taxas'])}")
print(f"Lucro em moeda vs só segurar — operação atual {r['operacao_atual']['lucro_em_moeda']:+.6f} | total {r['total']['lucro_em_moeda']:+.6f} BTC")
print(f"Grade íntegra: {g.invariante_ok() or g.estado != 'OPERANDO'}")
print("Eventos importantes/críticos:")
for e in ev:
    if e["nivel"] != "informativo": print(" ", t(e["tempo_ms"]), e["nivel"], e["tipo"], e["mensagem"][:100])
