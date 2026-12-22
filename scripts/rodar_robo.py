"""Liga tudo: robô (simulação), feed de mercado, avisos/Telegram, API e a tela, no MESMO endereço.
Uso: python scripts/rodar_robo.py [--porta 8000]   -> abra http://127.0.0.1:8000
O robô fica ocioso até você iniciar uma operação na tela. Parar: Ctrl+C (o estado é salvo)."""
import argparse, asyncio, os, signal, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uvicorn
from backend.api.main import app
from backend.analysis import cenario
from backend.config import carregar
from backend.db import database
from backend.engine.robo import Robo, montar_feed, retomar
from backend.engine.servico import servir
from backend.notifications.telegram import Telegram


def main():
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    a = argparse.ArgumentParser()
    a.add_argument("--porta", type=int, default=8000)
    args = a.parse_args()
    cfg = carregar()
    con = database.conectar(cfg.db_path); database.iniciar(con)
    robo = Robo.carregar(con, modo=cfg.trading_mode)
    feed = montar_feed(robo, cfg.db_path)
    retomar(robo, int(time.time() * 1000))
    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id) if cfg.telegram_token and cfg.telegram_chat_id else None
    web = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.porta, log_level="warning"))
    web.install_signal_handlers = lambda: None   # quem trata Ctrl+C é este script

    async def gerar_cenario():
        await cenario.ciclo(robo, cfg)

    async def rodar():
        tarefas = [asyncio.create_task(servir(robo, feed, tg, cfg.telegram_niveis,
                                             cenario=gerar_cenario)), asyncio.create_task(web.serve())]
        print(f"Pronto: http://127.0.0.1:{args.porta}  (modo {cfg.trading_mode}). Ctrl+C para parar.", flush=True)
        try:
            await asyncio.gather(*tarefas)
        finally:
            web.should_exit = True
            for t in tarefas:
                t.cancel()

    try:
        asyncio.run(rodar())
    except KeyboardInterrupt:
        if robo.grid:
            robo.grid.salvar()
        print("Parado e salvo.")


if __name__ == "__main__":
    main()
