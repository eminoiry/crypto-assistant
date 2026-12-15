"""O robô como um todo: dono do banco, da exchange simulada e (se houver) da grade.
Ele roda SEM grade ("ocioso") com o feed ligado, para o app ter preço e começar uma operação por comando.
Só o motor altera o robô; o app e o Telegram apenas inserem comandos (`comandos`)."""
import json
import time
from decimal import Decimal as D, InvalidOperation

from backend.engine.backtest import REGRAS_BTC
from backend.engine.retomar import marcar_inicio, repor_perdidas
from backend.exchange.base import ErroOrdem
from backend.exchange.paper import PaperExchange
from backend.market import candles
from backend.strategies import ESTRATEGIAS
from backend.strategies.grid_base import PARADO

TAXA_PAPER = D("0.001")                       # 0,10%, descontada da moeda recebida (gatilho A)
CARTEIRA_PADRAO = {"BTC": "0.5", "USDT": "20000"}
ESPACO_MAX = D("0.20")


def carteira_paper(con) -> dict:
    l = con.execute("SELECT valor FROM settings WHERE chave='paper_carteira'").fetchone()
    return json.loads(l[0]) if l else dict(CARTEIRA_PADRAO)


def converter_lucro_ligado(con, padrao: bool = False) -> bool:
    l = con.execute("SELECT valor FROM settings WHERE chave='converter_lucro'").fetchone()
    return (l[0] == "1") if l else padrao


class Robo:
    def __init__(self, con, grid=None, regras=REGRAS_BTC, modo: str = "paper"):
        self.con, self.grid, self.modo = con, grid, modo
        self.regras = grid.r if grid else regras
        self.simbolo = self.regras.simbolo
        self.dados_ok = lambda: True          # o feed troca isto por feed.atualizado

    @classmethod
    def carregar(cls, con, regras=REGRAS_BTC, modo: str = "paper"):
        ex = PaperExchange.carregar(con, [regras])
        l = con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()
        grid = ESTRATEGIAS[l[0]].restaurar(ex, con, regras.simbolo) if ex and l else None
        return cls(con, grid, regras, modo)

    # ---------- mercado ----------
    def ligar_feed(self, feed) -> None:
        self.dados_ok = feed.atualizado
        if self.grid:
            self.grid.dados_ok = self.dados_ok

    def preco_atual(self) -> D | None:
        if self.grid:
            return self.grid.ex.preco(self.simbolo)
        v = candles.ler(self.con, self.simbolo, "1m", 1)
        return v[-1].fechamento if v else None

    def ao_vela(self, v) -> None:
        """Vela ao vivo: move a grade (se houver). Ocioso: o Gravador já guardou a vela, o preço sai dela."""
        g = self.grid
        if not g or v.simbolo != self.simbolo or v.intervalo != "1m":
            return
        g.tick(v.fechamento, v.abertura_ms)
        if v.fechada:
            g.ultima_vela_ms = v.abertura_ms
        g.salvar()

    def repor(self) -> None:
        if self.grid:
            repor_perdidas(self.grid, candles.ler(self.con, self.simbolo, "1m", 1500))

    def evento(self, nivel: str, tipo: str, msg: str) -> None:
        if self.grid:
            self.grid._evento(nivel, tipo, msg)
        else:
            self.con.execute("INSERT INTO events (tempo_ms, nivel, tipo, mensagem) VALUES (?,?,?,?)",
                             (int(time.time() * 1000), nivel, tipo, msg))
        self.con.commit()

    # ---------- comandos que só o robô entende ----------
    def iniciar(self, d: dict) -> str:
        """Valida DE NOVO (a API já validou, mas o motor não confia em ninguém) e monta a grade. Devolve o resultado."""
        if self.modo != "paper":
            return "rejeitado: esta versão só opera em simulação"
        if self.grid and self.grid.estado != PARADO:
            return "rejeitado: já existe uma operação em andamento"
        if d.get("simbolo", self.simbolo) != self.simbolo:
            return f"rejeitado: par {d.get('simbolo')} ainda não é suportado"
        try:
            classe = ESTRATEGIAS[d["estrategia"]]
            esp, qtd, usdt = D(str(d["espaco"])), D(str(d["qtd"])), D(str(d["usdt_reservado"]))
        except (KeyError, InvalidOperation, TypeError):
            return "rejeitado: dados inválidos"
        if not (D(0) < esp <= ESPACO_MAX) or qtd <= 0 or usdt <= 0:
            return "rejeitado: espaçamento, quantidade ou USDT fora do permitido"
        preco = self.preco_atual()
        if preco is None or not self.dados_ok():
            return "rejeitado: sem dados de mercado atualizados"
        ex = self.grid.ex if self.grid else PaperExchange(
            {k: D(v) for k, v in carteira_paper(self.con).items()}, [self.regras], {self.simbolo: preco}, TAXA_PAPER)
        if self.grid:
            ex.definir_preco(self.simbolo, preco)
        nova = classe(ex, self.simbolo, qtd, usdt, esp, con=self.con, dados_ok=self.dados_ok,
                      converter_lucro=converter_lucro_ligado(self.con))
        if self.grid:
            nova.herdar(self.grid)
        try:
            nova.iniciar(preco, reinicio=self.grid is not None)
        except ErroOrdem as e:
            return f"falhou: {e}"
        marcar_inicio(nova, int(time.time() * 1000))
        self.grid = nova
        nova.salvar()
        return "ok"

    def converter_lucro(self, ligado: bool) -> str:
        self.con.execute("INSERT OR REPLACE INTO settings VALUES ('converter_lucro', ?)", ("1" if ligado else "0",))
        if self.grid:
            self.grid.converter_lucro = ligado
        return "ok"

    def parar_tudo(self) -> str:
        if not self.grid:
            return "rejeitado: nenhuma operação em andamento"
        self.grid.parar_tudo()
        return "ok"


def montar_feed(robo: "Robo", caminho_db: str, conectar=None, sincronizar_fn=None):
    """Liga o mercado ao robô: cada vela é gravada e move a grade (se houver). Devolve o Feed."""
    from backend.market import feed as f
    gravador, sinc = f.Gravador(caminho_db), sincronizar_fn or f.sincronizar

    def ao_vela(v):
        gravador(v)
        robo.ao_vela(v)

    kw = {"conectar": conectar} if conectar else {}
    feed = f.Feed([robo.simbolo], ["1m"], ao_vela,
                  ao_conectar=lambda: sinc(caminho_db, [robo.simbolo], ["1m"], 1000), ao_sincronizado=robo.repor, **kw)
    robo.ligar_feed(feed)
    return feed


def retomar(robo: "Robo", agora_ms: int) -> None:
    """Início do processo com operação salva: avisa quanto tempo ficou desligado e repassa as velas perdidas."""
    from backend.market import feed as mercado
    g = robo.grid
    if not g:
        return
    ult = robo.con.execute("SELECT atualizado_em FROM bot_state WHERE id=1").fetchone()[0]
    g._evento("importante", "robo_retomado", f"Ficou desligado ~{(agora_ms - ult) / 60000:.0f} min; repassando velas perdidas.")
    perdidas = mercado.baixar_periodo(robo.simbolo, "1m", g.ultima_vela_ms + 1, agora_ms)
    candles.salvar(robo.con, perdidas)
    n = repor_perdidas(g, perdidas)
    g._evento("informativo", "velas_repostas", f"{n} velas de 1m repassadas. Estado: {g.estado}")
    g.salvar()
