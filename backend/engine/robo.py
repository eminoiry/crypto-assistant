"""O robô como um todo: dono do banco, da exchange simulada e (se houver) da grade.
Ele roda SEM grade ("ocioso") com o feed ligado, para o app ter preço e começar uma operação por comando.
Só o motor altera o robô; o app e o Telegram apenas inserem comandos (`comandos`)."""
import json
import time
from contextlib import contextmanager
from decimal import Decimal as D, InvalidOperation

import httpx

from backend import exchange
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
        self.corretora = grid.ex if grid and modo == "testnet" else None
        self._recarregar_pendente = False
        if grid:
            grid.converter_lucro = converter_lucro_ligado(con, grid.converter_lucro)

    # ---------- recuperação ----------
    @contextmanager
    def atomico(self):
        """Tudo ou nada: o que for interrompido no meio (erro, banco travado, encerramento) é jogado fora e o robô
        volta ao último estado SALVO. Na Testnet, o que aconteceu na Binance é relido a partir dele."""
        if self._recarregar_pendente:
            self.recarregar()
        try:
            yield
        except BaseException:
            self.recarregar()
            raise

    def recarregar(self) -> None:
        self._recarregar_pendente = True      # se a releitura falhar, nada é feito nem salvo até conseguir
        self.con.rollback()
        cor = self.corretora
        if cor:
            ex = type(cor).carregar(self.con, cor.api, cor.regras(self.simbolo)) or cor
            ex._visto = cor._visto      # só o "respondeu há pouco" (evita alarme falso); `conferido` recomeça falso
        else:
            ex = exchange.carregar(self.con, self.regras)
        l = self.con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()
        grid = ESTRATEGIAS[l[0]].restaurar(ex, self.con, self.simbolo, dados_ok=self.dados_ok) if ex and l else None
        if grid:
            grid.converter_lucro = converter_lucro_ligado(self.con)
        self.grid = grid
        if cor:
            self.corretora = ex
        self._recarregar_pendente = False

    @classmethod
    def carregar(cls, con, regras=REGRAS_BTC, modo: str = "paper"):
        ex = exchange.carregar(con, regras)
        if ex:
            regras = ex.regras(regras.simbolo)
        l = con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()
        grid = ESTRATEGIAS[l[0]].restaurar(ex, con, regras.simbolo) if ex and l else None
        return cls(con, grid, regras, modo)

    # ---------- mercado ----------
    def ligar_feed(self, feed) -> None:
        # `self.corretora` é relida a cada chamada: ela é trocada quando o estado é recarregado.
        self.dados_ok = ((lambda: feed.atualizado() and self.corretora.recente() and self.corretora.conferido)
                         if self.corretora else feed.atualizado)
        if self.grid:
            self.grid.dados_ok = self.dados_ok

    def preco_atual(self) -> D | None:
        if self.grid:
            return self.grid.ex.preco(self.simbolo)
        v = candles.ler(self.con, self.simbolo, "1m", 1)
        return v[-1].fechamento if v else None

    def ao_vela(self, v) -> None:
        """Vela ao vivo: move a grade (se houver). Ocioso: o Gravador já guardou a vela, o preço sai dela."""
        if v.simbolo != self.simbolo or v.intervalo != "1m":
            return
        with self.atomico():
            g = self.grid
            if not g:
                return
            g.tick(v.fechamento, v.abertura_ms)
            if v.fechada:
                g.ultima_vela_ms = v.abertura_ms
            g.salvar()

    def repor(self) -> None:
        if self.grid and not self.corretora:   # na Testnet as ordens vivem na Binance: repassar velas criaria alarmes falsos
            with self.atomico():
                repor_perdidas(self.grid, candles.ler(self.con, self.simbolo, "1m", 1500))

    def evento(self, nivel: str, tipo: str, msg: str) -> None:
        if self.grid:
            self.grid._evento(nivel, tipo, msg)
        else:
            self.con.execute("INSERT INTO events (tempo_ms, nivel, tipo, mensagem) VALUES (?,?,?,?)",
                             (int(time.time() * 1000), nivel, tipo, msg))
        self.con.commit()

    # ---------- corretora (Testnet) ----------
    def buscar(self, antes=None):
        cor = self.corretora
        return cor, cor.buscar(antes)

    def vigiar_corretora(self) -> None:
        """Um aviso quando a conta deixa de responder (chave revogada, Binance fora) e outro quando volta."""
        calada = not self.corretora.recente()
        if calada == getattr(self, "_corretora_calada", False):
            return
        self._corretora_calada = calada
        if calada:
            self.evento("critico", "corretora_sem_resposta", "A Binance não está respondendo sobre a sua conta. O robô não cria ordens novas até voltar.")
        else:
            self.evento("importante", "corretora_voltou", "A Binance voltou a responder.")

    def aplicar(self, lido) -> None:
        """Entrega à grade o que a Binance contou; qualquer coisa que não bate pausa o robô e avisa."""
        de, bruto = lido
        if de is not self.corretora:          # foto pedida antes de um recarregamento: está velha, descarta
            return
        with self.atomico():
            g, cor = self.grid, self.corretora
            em_uso = set()
            if g:
                em_uso = {n.ordem for n in g.niveis.values() if n.ordem} | ({g.ordem_avulsa} if g.ordem_avulsa else set())
            abertas = {o.id for o in cor.ordens_abertas()}
            cor.aplicar(bruto, em_uso)
            if g:
                g.processar(cor.drenar())
                if g.pausado:
                    g.recolher()              # cancelamentos que não confirmaram antes
                for i in abertas:             # o que a limpeza cancelou não fica "ABERTA" no histórico
                    if cor.ordem(i).status == "CANCELADA":
                        g._atualizar_ordem(i, "CANCELADA")
            cor.tomar_recuperadas()           # sem grade, não há onde registrar
            if cor.problemas:
                if g:
                    g.pausar()
                for p in cor.problemas:       # sem commit aqui: o aviso é gravado junto com o estado
                    msg = p + " Robô pausado." if g else p
                    if g:
                        g._evento("critico", "corretora_divergente", msg)
                    else:
                        self.evento("critico", "corretora_divergente", msg)
                cor.problemas.clear()
            if g:
                g.salvar()
            else:
                cor.salvar(self.con)

    # ---------- comandos que só o robô entende ----------
    def iniciar(self, d: dict) -> str:
        """Valida DE NOVO (a API já validou, mas o motor não confia em ninguém) e monta a grade. Devolve o resultado."""
        if self.modo not in ("paper", "testnet"):
            return "rejeitado: esta versão só opera em simulação ou na Testnet"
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
        ex = self.grid.ex if self.grid else self.corretora or PaperExchange(
            {k: D(v) for k, v in carteira_paper(self.con).items()}, [self.regras], {self.simbolo: preco}, TAXA_PAPER)
        execs = ex.definir_preco(self.simbolo, preco)
        if self.grid:
            self.grid.processar(execs)
            if self.grid.ordem_avulsa:
                try:
                    self.grid.cancelar_recompra()
                except ErroOrdem as e:
                    return f"rejeitado: {e}"
        nova = classe(ex, self.simbolo, qtd, usdt, esp, con=self.con, dados_ok=self.dados_ok,
                      converter_lucro=converter_lucro_ligado(self.con))
        if self.grid:
            nova.herdar(self.grid)
        marcar_inicio(nova, int(time.time() * 1000))     # antes: o início já é gravado com a marca
        try:
            nova.iniciar(preco, reinicio=self.grid is not None)
        except ErroOrdem as e:
            return f"falhou: {e}"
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


def montar_feed(robo: "Robo", caminho_db: str, conectar=None, sincronizar_fn=None, **urls):
    """Liga o mercado ao robô: cada vela é gravada e move a grade (se houver). Devolve o Feed."""
    from backend.market import feed as f
    gravador, sinc = f.Gravador(caminho_db), sincronizar_fn or f.sincronizar
    if "rest" in urls:                       # Testnet: as velas vêm do mesmo livro onde as ordens ficam
        baixar = lambda s, i, n: f.baixar_historico(s, i, n, url=urls["rest"])
        sinc = sincronizar_fn or (lambda *a: f.sincronizar(*a, baixar=baixar))

    def ao_vela(v):
        gravador(v)
        robo.ao_vela(v)

    kw = {"conectar": conectar} if conectar else {}
    if "ws" in urls:
        kw["ws"] = urls["ws"]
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
    if robo.corretora:
        g._evento("importante", "robo_retomado", f"Ficou desligado ~{(agora_ms - ult) / 60000:.0f} min; conferindo as ordens na Binance.")
        g.salvar()
        return
    g._evento("importante", "robo_retomado", f"Ficou desligado ~{(agora_ms - ult) / 60000:.0f} min; repassando velas perdidas.")
    try:
        perdidas = mercado.baixar_periodo(robo.simbolo, "1m", g.ultima_vela_ms + 1, agora_ms)
    except (httpx.HTTPError, OSError):        # sem internet: a reposição acontece quando o feed conectar
        g._evento("importante", "sem_internet", "Sem internet para repassar o período desligado; tento ao conectar.")
        g.salvar()
        return
    candles.salvar(robo.con, perdidas)
    n = repor_perdidas(g, perdidas)
    g._evento("informativo", "velas_repostas", f"{n} velas de 1m repassadas. Estado: {g.estado}")
    g.salvar()
