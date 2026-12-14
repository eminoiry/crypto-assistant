"""Teste REAL do Telegram, sem mexer em nada de verdade (só um robô simulado num banco temporário).
Antes: token e chat id no .env (veja o README). Uso: python scripts/testar_telegram.py
O que acontece: chega no seu Telegram um aviso de TESTE com o botão "Pausar robô". Toque nele, depois em
"Sim, pausar". O script mostra na tela quando o robô simulado pausou (2 min de limite)."""
import asyncio, os, sys
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.config import carregar
from backend.db import database
from backend.engine.backtest import REGRAS_BTC
from backend.engine.servico import servir
from backend.exchange.paper import PaperExchange
from backend.notifications.telegram import Telegram
from backend.strategies.conservador import Conservador

cfg = carregar()
if not (cfg.telegram_token and cfg.telegram_chat_id):
    sys.exit("Falta TELEGRAM_BOT_TOKEN e/ou TELEGRAM_CHAT_ID no .env (passo a passo no README, seção Telegram).")

CAMINHO = "data/teste_telegram.db"
for f in (CAMINHO, CAMINHO + "-wal", CAMINHO + "-shm"):
    if os.path.exists(f):
        os.remove(f)
con = database.conectar(CAMINHO); database.iniciar(con)
ex = PaperExchange({"BTC": D("0.3"), "USDT": D("15000")}, [REGRAS_BTC], {"BTCUSDT": D("50000")})
g = Conservador(ex, "BTCUSDT", D("0.3"), D("15000"), con=con)
g.iniciar(D("50000"))
g._evento("importante", "alta_forte", "TESTE: este é só um teste do robô simulado. Toque em Pausar robô para ver o fluxo.")
g.salvar()


class FeedParado:                      # sem mercado de verdade: só queremos ver o Telegram
    reconexoes, ultimo_erro_callback = 0, None
    def atualizado(self): return True
    async def rodar(self): await asyncio.sleep(3600)


async def main():
    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id)
    tarefa = asyncio.create_task(servir(g, FeedParado(), tg, cfg.telegram_niveis, cmd_s=1, despacho_s=1, monitor_s=30))
    print("Aguardando seus toques no Telegram (até 2 minutos)...")
    for i in range(120):
        await asyncio.sleep(1)
        if i == 5:
            est = con.execute("SELECT telegram_estado FROM events WHERE tipo='alta_forte'").fetchone()[0]
            print("Aviso de teste:", "ENVIADO ao Telegram" if est == "enviada" else f"estado '{est}' (erro: {tg.ultimo_erro})")
        if g.pausado:
            print(f"OK! Robô simulado PAUSADO pelo Telegram. Ordens abertas agora: {len(ex.ordens_abertas())} (esperado 0).")
            break
    else:
        print("Tempo esgotado: o robô não foi pausado. Você tocou em 'Pausar robô' e depois em 'Sim, pausar'?")
    tarefa.cancel()
    print("Comandos registrados:", [tuple(r) for r in con.execute("SELECT tipo, origem, resultado FROM comandos")])

try:
    asyncio.run(main())
except KeyboardInterrupt:
    pass
