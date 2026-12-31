"""Tarefas que rodam junto do robô no mesmo loop: feed, comandos (por relógio), despacho de avisos e Telegram.
Telegram é opcional: sem token, só o app recebe os avisos."""
import asyncio
import time
import traceback

from backend.engine import comandos
from backend.exchange.base import ErroOrdem
from backend.notifications import central
from backend.portfolio import painel


async def _a_cada(segundos, fn, ao_errar, primeiro=0.0):
    await asyncio.sleep(primeiro)   # o monitor espera o feed conectar antes de julgar "sem dados"
    while True:
        try:
            r = fn()
            if asyncio.iscoroutine(r):
                await r
        except asyncio.CancelledError:
            raise
        except Exception as e:                    # noqa: BLE001 - nunca derruba o laço; vira aviso (sem repetir)
            ao_errar(fn, e)
        await asyncio.sleep(segundos)


def resumo_saude(robo, feed, desde_s: float) -> str:
    """Mensagem periódica: está vivo? Sem saldo nem valores (vai para o Telegram)."""
    g, agora = robo.grid, int(time.time() * 1000)
    criticos = robo.con.execute("SELECT COUNT(*) FROM events WHERE nivel='critico' AND tempo_ms > ?", (agora - 3600_000,)).fetchone()[0]
    linhas = [f"Saúde: robô ligado há {desde_s / 3600:.0f} h ({robo.modo}).",
              "Preço chegando: sim." if feed.atualizado() else "Preço chegando: NÃO.",
              "Sem operação." if g is None else
              f"Operação: {g.estado}{', pausado' if g.pausado else ''}. Ordens abertas: {sum(1 for n in g.niveis.values() if n.ordem)}. Ciclos: {g.ciclos}."]
    if robo.corretora:
        linhas.append("Binance respondendo: sim." if robo.corretora.recente() else "Binance respondendo: NÃO.")
    linhas.append(f"Avisos críticos na última hora: {criticos}.")
    return "\n".join(linhas)


async def servir(alvo, feed, tg=None, niveis_padrao="critico,importante", cmd_s=1.5, despacho_s=2.0, monitor_s=30.0, cenario=None, cenario_s=3.0, saude_horas=0.0):
    from backend.engine.robo import Robo
    robo = alvo if isinstance(alvo, Robo) else Robo(alvo.con, grid=alvo)   # aceita também uma grade avulsa
    con = robo.con
    estado = {"sem_dados": False, "desde": 0.0, "erro_cb": None, "erros": {}}

    def ao_errar(fn, e):   # o registro é sempre; o aviso, no máximo um por hora por (tarefa, tipo de erro)
        traceback.print_exception(e)
        chave = (getattr(fn, "__name__", "tarefa"), type(e).__name__)
        if time.monotonic() - estado["erros"].get(chave, -3600) < 3600:
            return
        estado["erros"][chave] = time.monotonic()
        try:
            robo.evento("critico", "erro_interno", f"Erro interno em {chave[0]} ({chave[1]}). Veja os registros.")
        except Exception as falha:   # noqa: BLE001 - banco travado ou disco cheio: o laço continua
            traceback.print_exception(falha)

    def comandos_():
        comandos.consumir(robo)

    def despachar():
        central.rotear(con, niveis_padrao)

    def monitorar():
        if robo.corretora:
            robo.vigiar_corretora()
        if robo.grid:
            p = robo.grid.ex.preco(robo.simbolo)
            painel.atualizar_pior_queda(con, robo.grid.patrimonio_em_moeda(p))
            painel.registrar_ganho(con, robo.grid.lucro_total_em_moeda(p), p, int(time.time() * 1000))
        con.execute("INSERT OR REPLACE INTO settings VALUES ('heartbeat', ?)", (str(int(time.time() * 1000)),))
        if not feed.atualizado() and not estado["sem_dados"]:
            estado["sem_dados"], estado["desde"] = True, time.monotonic()
            robo.evento("critico", "feed_sem_dados", "Sem dados de mercado. O robô não cria ordens novas até voltar.")
        elif feed.atualizado() and estado["sem_dados"]:   # só avisa "voltou" quando voltou DE VERDADE
            estado["sem_dados"] = False
            seg = time.monotonic() - estado["desde"]
            tempo = f"{seg:.0f} s" if seg < 90 else f"{seg / 60:.0f} min"
            robo.evento("importante", "feed_reconectou", f"Conexão de mercado voltou após ~{tempo}.")
        if feed.ultimo_erro_callback and type(feed.ultimo_erro_callback).__name__ != estado["erro_cb"]:
            estado["erro_cb"] = type(feed.ultimo_erro_callback).__name__
            robo.evento("critico", "erro_interno", f"Erro interno do robô ({estado['erro_cb']}). Veja os registros.")
        con.commit()

    con.execute("INSERT OR REPLACE INTO settings VALUES ('heartbeat', ?)", (str(int(time.time() * 1000)),))   # já "ativo" na partida
    con.commit()
    tarefas = [asyncio.create_task(feed.rodar()), asyncio.create_task(_a_cada(cmd_s, comandos_, ao_errar)),
               asyncio.create_task(_a_cada(despacho_s, despachar, ao_errar)),
               asyncio.create_task(_a_cada(monitor_s, monitorar, ao_errar, primeiro=monitor_s))]
    if robo.corretora:
        async def corretora():
            antes = {o.id for o in robo.corretora.ordens_abertas()}      # foto tirada no laço, não na outra thread
            robo.aplicar(await asyncio.to_thread(robo.buscar, antes))
        def falhou(fn, e):               # sem resposta é passageiro (os dados ficam velhos e nada é criado)
            if not isinstance(e, ErroOrdem):
                ao_errar(fn, e)
        tarefas.append(asyncio.create_task(_a_cada(3.0, corretora, falhou)))
    if cenario:
        tarefas.append(asyncio.create_task(_a_cada(cenario_s, cenario, ao_errar, primeiro=10.0)))
    if tg:
        tarefas.append(asyncio.create_task(_a_cada(despacho_s, lambda: tg.enviar_pendentes(con), ao_errar)))
        async def telegram():
            await tg.polling(con)
        tarefas.append(asyncio.create_task(_a_cada(despacho_s, telegram, ao_errar)))
        if saude_horas > 0:     # a primeira sai 1 min depois de ligar: também avisa que o robô reiniciou
            ligado = time.monotonic()
            async def saude():
                await tg.enviar(resumo_saude(robo, feed, time.monotonic() - ligado))
            tarefas.append(asyncio.create_task(_a_cada(saude_horas * 3600, saude, ao_errar, primeiro=60.0)))
    try:
        await asyncio.gather(*tarefas)
    finally:
        for t in tarefas:
            t.cancel()
