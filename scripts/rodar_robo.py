"""Liga tudo: robô (simulação), feed de mercado, avisos/Telegram, API e a tela, no MESMO endereço.
Uso: python scripts/rodar_robo.py [--porta 8000]   -> abra http://127.0.0.1:8000
O robô fica ocioso até você iniciar uma operação na tela. Parar: Ctrl+C (o estado é salvo)."""
import argparse, asyncio, contextlib, os, signal, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uvicorn
from backend.api.main import app
from backend.analysis import cenario
from backend.config import carregar
from backend.db import database
from backend.engine.robo import Robo, montar_feed, retomar
from backend.engine.servico import servir
from backend.exchange import binance, modo_do_banco
from backend.notifications.telegram import Telegram


def preparar_testnet(cfg, con):
    if not (cfg.binance_key and cfg.binance_secret):
        sys.exit("Faltam BINANCE_API_KEY e BINANCE_API_SECRET da Testnet no .env (crie em https://testnet.binance.vision).")
    api = binance.Api(cfg.binance_key, cfg.binance_secret)
    espera = 5
    while True:
        try:
            regras = binance.ler_regras(api, "BTCUSDT")
            # remontada a cada tentativa: conectar() altera o estado aos poucos
            ex = binance.BinanceExchange.carregar(con, api, regras) or binance.BinanceExchange(regras, api)
            ex.conectar()
            break
        except binance.Incerto as e:      # sem internet ou Binance fora: espera (chave recusada não cai aqui)
            print(f"Sem resposta da Testnet ({e}). Tento de novo em {espera} s.", flush=True)
            time.sleep(espera)
            espera = min(espera * 2, 60)
        except binance.Limite as e:       # insistir antes da hora só aumenta o bloqueio
            print(f"A Binance pediu para esperar ({e}).", flush=True)
            time.sleep(e.espera)
        except binance.ErroOrdem as e:
            sys.exit(f"Não consegui entrar na Testnet: {e}")
    ex.salvar(con)
    return ex


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--porta", type=int, default=8000)
    a.add_argument("--host", default="127.0.0.1", help="0.0.0.0 abre na rede de casa (exige APP_SENHA)")
    args = a.parse_args()
    cfg = carregar()
    if args.host != "127.0.0.1" and len(os.getenv("APP_SENHA", "")) < 8:
        sys.exit("Para abrir na rede, defina APP_SENHA (8 caracteres ou mais) no .env.")
    con = database.conectar(cfg.db_path); database.iniciar(con)
    if cfg.trading_mode == "real":
        sys.exit("O modo real ainda não existe. Use TRADING_MODE=paper ou testnet.")
    gravado = con.execute("SELECT 1 FROM settings WHERE chave='modo'").fetchone() or con.execute("SELECT 1 FROM bot_state").fetchone()
    if gravado and modo_do_banco(con) != cfg.trading_mode:
        sys.exit(f"Este banco é do modo {modo_do_banco(con)}; não vou misturar com {cfg.trading_mode}.")
    con.execute("INSERT OR REPLACE INTO settings VALUES ('modo', ?)", (cfg.trading_mode,))
    con.commit()
    corretora = None
    if cfg.trading_mode == "testnet":
        corretora = preparar_testnet(cfg, con)
    robo = Robo.carregar(con, modo=cfg.trading_mode)
    if corretora:
        robo.corretora, robo.regras = corretora, corretora.regras("BTCUSDT")
        if robo.grid:
            robo.grid.ex, robo.grid.r = corretora, robo.regras
    feed = montar_feed(robo, cfg.db_path, **({"rest": binance.REST_VELAS, "ws": binance.WS} if corretora else {}))
    retomar(robo, int(time.time() * 1000))
    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id) if cfg.telegram_token and cfg.telegram_chat_id else None
    web = uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.porta, log_level="warning"))
    web.capture_signals = contextlib.nullcontext   # quem trata Ctrl+C e SIGTERM é este script

    async def gerar_cenario():
        await cenario.ciclo(robo, cfg)

    async def rodar():
        # O sinal só é atendido entre uma tarefa e outra, nunca no meio de uma conta.
        parar = asyncio.Event()
        for sinal in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(sinal, parar.set)
        motor = asyncio.create_task(servir(robo, feed, tg, cfg.telegram_niveis, cenario=gerar_cenario, saude_horas=cfg.saude_horas))
        site = asyncio.create_task(web.serve())
        print(f"Pronto: http://127.0.0.1:{args.porta}  (modo {cfg.trading_mode}). Ctrl+C para parar.", flush=True)
        fim, _ = await asyncio.wait({motor, site, asyncio.create_task(parar.wait())}, return_when=asyncio.FIRST_COMPLETED)
        web.should_exit = True          # o site desliga sozinho; o motor é cancelado
        motor.cancel()
        await asyncio.gather(motor, site, return_exceptions=True)
        for t in fim & {motor, site}:   # se um deles caiu sozinho, o erro aparece
            t.result()
        print("Parado.")                # o estado já é salvo a cada passo

    asyncio.run(rodar())


if __name__ == "__main__":
    main()
