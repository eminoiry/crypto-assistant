"""Executor de simulação mínimo: cada vela de 1m ao vivo move o preço do PaperExchange,
o grid reage e o estado é salvo. Só cria ordens se o feed estiver atualizado (plano 10.6)."""
from backend.market.candles import Vela


class RunnerPaper:
    def __init__(self, grid, intervalo: str = "1m"):
        self.grid, self.intervalo = grid, intervalo

    def ao_vela(self, vela: Vela) -> None:
        if vela.simbolo != self.grid.simbolo or vela.intervalo != self.intervalo:
            return
        self.grid.tick(vela.fechamento, vela.abertura_ms)
        if vela.fechada:   # a vela em andamento só conta como vista quando fechar (a reposição a repassa inteira)
            self.grid.ultima_vela_ms = vela.abertura_ms
        self.grid.salvar()


def montar_paper(caminho_db: str, grid, conectar=None, sincronizar_fn=None):
    """Liga tudo: vela ao vivo -> grava no banco + move o grid simulado. Devolve o Feed (use `await feed.rodar()`).
    O grid só cria ordens novas enquanto o feed estiver atualizado."""
    from backend.engine.retomar import repor_perdidas
    from backend.market import candles, feed as f
    gravador, runner = f.Gravador(caminho_db), RunnerPaper(grid)
    sinc = sincronizar_fn or f.sincronizar

    def ao_vela(v):
        gravador(v)
        runner.ao_vela(v)

    def repor():   # roda na thread do loop: velas perdidas durante a queda passam pelo grid como no reinício
        if grid.con is not None:
            repor_perdidas(grid, candles.ler(grid.con, grid.simbolo, "1m", 1500))

    kw = {"conectar": conectar} if conectar else {}
    feed = f.Feed([grid.simbolo], ["1m"], ao_vela,
                  ao_conectar=lambda: sinc(caminho_db, [grid.simbolo], ["1m"], 1000), ao_sincronizado=repor, **kw)
    grid.dados_ok = feed.atualizado
    return feed
