"""Simulação de ponta a ponta com DADOS REAIS de mercado e dinheiro de mentira (nenhuma ordem real).
Pode ficar dias ligada. Se cair/desligar, rode de novo: ela retoma do banco e repassa as velas perdidas.
Uso: python scripts/simular_ao_vivo.py [--db data/simulacao.db] [--btc 0.3] [--usdt N]
Parar: Ctrl+C. Depois: python scripts/relatorio_simulacao.py"""
import argparse, asyncio, os, signal, sys, time
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import httpx
from backend.db import database
from backend.engine.backtest import REGRAS_BTC
from backend.engine.retomar import marcar_inicio, repor_perdidas
from backend.config import carregar
from backend.engine.runner import montar_paper
from backend.engine.servico import servir
from backend.notifications.telegram import Telegram
from backend.exchange.paper import PaperExchange
from backend.market import candles, feed as mercado
from backend.strategies import ESTRATEGIAS

SIM = "BTCUSDT"


def agora_ms(): return int(time.time() * 1000)


def main():
    signal.signal(signal.SIGINT, signal.default_int_handler)   # funciona também quando iniciado em segundo plano
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    a = argparse.ArgumentParser()
    a.add_argument("--db", default="data/simulacao.db")
    a.add_argument("--btc", default="0.3")
    a.add_argument("--usdt", default=None, help="USDT reservado (padrão: BTC × preço)")
    a.add_argument("--espaco", default=None, help="espaço entre degraus (padrão: GRID_ESPACO do .env, 0.01)")
    a.add_argument("--estrategia", default="conservador", choices=list(ESTRATEGIAS), help="só vale em início novo")
    a.add_argument("--venda-btc", default=None, help="experimento: cada venda fixa, em BTC; ou 'igual' = mesmo valor da compra no preço inicial (com --compra-usdt)")
    a.add_argument("--compra-usdt", default=None, help="experimento: cada compra fixa, em USDT (com --venda-btc)")
    a.add_argument("--sem-stops", action="store_true", help="experimento: tira SL/SG do caminho para comparar só o espaçamento")
    args = a.parse_args()
    con = database.conectar(args.db); database.iniciar(con)
    preco = D(httpx.get("https://api.binance.com/api/v3/ticker/price", params={"symbol": SIM}, timeout=15).json()["price"])
    ex = PaperExchange.carregar(con, [REGRAS_BTC])
    nome = (con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone() or [args.estrategia])[0]
    grid = ESTRATEGIAS[nome].restaurar(ex, con, SIM) if ex else None
    if grid:   # RETOMADA
        ult = con.execute("SELECT atualizado_em FROM bot_state WHERE id=1").fetchone()[0]
        grid.con = con
        grid._evento("importante", "robo_retomado", f"Ficou desligado ~{(agora_ms() - ult) / 60000:.0f} min; repassando velas perdidas.")
        perdidas = mercado.baixar_periodo(SIM, "1m", grid.ultima_vela_ms + 1, agora_ms())
        candles.salvar(con, perdidas)   # sem isto o relatório contaria buracos depois de uma parada longa
        n = repor_perdidas(grid, perdidas)
        grid._evento("informativo", "velas_repostas", f"{n} velas de 1m repassadas. Estado: {grid.estado}")
    else:      # INÍCIO
        usdt = D(args.usdt) if args.usdt else (D(args.btc) * preco).quantize(D(1))
        ex = PaperExchange({"BTC": D(args.btc), "USDT": usdt}, [REGRAS_BTC], {SIM: preco})
        kw = {}
        if args.compra_usdt and args.venda_btc:
            kw["compra_fixa_usdt"] = D(args.compra_usdt)   # as 3 vendas fixas somam qtd_total
        if args.sem_stops:
            kw.update(sl=D(1), sg=D(10 ** 9))
        venda = None
        if kw.get("compra_fixa_usdt"):
            venda = (kw["compra_fixa_usdt"] / preco).quantize(D("0.00001"), rounding="ROUND_FLOOR") \
                if args.venda_btc == "igual" else D(args.venda_btc)
        qtd = venda * 3 if venda else D(args.btc)
        grid = ESTRATEGIAS[args.estrategia](ex, SIM, qtd, usdt, D(args.espaco or carregar().grid_espaco), con=con, **kw)
        grid.iniciar(preco)
        marcar_inicio(grid, agora_ms())
        grid._evento("informativo", "simulacao_iniciada", f"BTC {args.btc}, USDT {usdt}, P0 {preco}")
    grid.salvar()
    feed = montar_paper(args.db, grid)

    cfg = carregar()
    tg = Telegram(cfg.telegram_token, cfg.telegram_chat_id) if cfg.telegram_token and cfg.telegram_chat_id else None

    async def rodar():
        async def status():
            while True:
                await asyncio.sleep(30)
                print(time.strftime("%H:%M:%S"), grid.estado, "pausado" if grid.pausado else "", "ciclos", grid.ciclos_total(),
                      "reconexões", feed.reconexoes, "erro_cb", feed.ultimo_erro_callback, flush=True)
        t = asyncio.create_task(status())
        try:
            await servir(grid, feed, tg, cfg.telegram_niveis)
        finally:
            t.cancel()

    try:
        asyncio.run(rodar())
    except KeyboardInterrupt:
        grid.salvar()
        print("Parado e salvo. Rode de novo para retomar.")


if __name__ == "__main__":
    main()
