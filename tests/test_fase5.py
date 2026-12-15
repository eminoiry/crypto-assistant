from decimal import Decimal as D
import json
import pytest
from backend.db import database
from backend.engine import comandos
from backend.exchange.base import RegrasPar, ErroOrdem
from backend.exchange.paper import PaperExchange
from backend.strategies.agressivo import Agressivo
from backend.strategies.conservador import Conservador
from backend.strategies import grid_base as gb

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def novo(classe=Agressivo, btc="0.3", usdt="20000", con=None, **kw):
    ex = PaperExchange({"BTC": D(btc), "USDT": D(usdt)}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    g = classe(ex, "BTCUSDT", D(btc), D(usdt), con=con, **kw)
    g.iniciar(D("50000"))
    return ex, g


def banco():
    con = database.conectar(":memory:"); database.iniciar(con); return con


# ---------- Agressiva ----------
def test_sl_sobe_a_cada_marco_e_nunca_desce():
    ex, g = novo()
    sl0 = g.sl
    g.tick(D("52500")); sl1 = g.sl                     # marco +1
    assert sl1 > sl0 and sl1 == g._preco(-3, "BUY")
    g.tick(D("55125")); sl2 = g.sl                     # marco +2
    assert sl2 > sl1
    g.tick(D("50000")); g.tick(D("47000"))             # preço volta: SL não desce
    assert g.sl == sl2 and g.marco == 2
    g.tick(D("55125")); assert g.sl == sl2             # repetir o marco não sobe de novo


def test_sl_mais_alto_trava_ganho_antes_do_sl_original():
    ex, g = novo()
    for p in ("52500", "55125", "57900"): g.tick(D(p))
    assert g.sl == g._preco(-1, "BUY")
    g.tick(D("47000"))                                  # abaixo do SL novo (47619), acima do SL original (40725)
    assert g.estado == gb.PAUSADO_SL


def test_conservador_nao_sobe_sl():
    ex, g = novo(Conservador)
    sl0 = g.sl
    g.tick(D("55125"))
    assert g.sl == sl0


def test_sg_so_sobe_com_aprovacao_e_ate_la_vale_o_atual():
    con = banco()
    ex, g = novo(con=con)
    sg0 = g.sg
    eid = g.propor_subida_sg("notícias e correlação favoráveis")
    assert eid and g.propor_subida_sg("outra") is None                      # uma proposta por vez
    assert g.sg == sg0                                                      # nada muda sozinho
    ev = con.execute("SELECT acao, acao_estado, nivel FROM events WHERE id=?", (eid,)).fetchone()
    assert (ev["acao"], ev["acao_estado"], ev["nivel"]) == ("aprovar_sg", "pendente", "importante")
    assert g.responder_proposta(eid, True, g.operacao_id, D("52000")) == "aprovada"
    assert g.sg > sg0 and con.execute("SELECT acao_estado FROM events WHERE id=?", (eid,)).fetchone()[0] == "aprovada"


def test_proposta_recusada_antiga_ou_vencida_nao_muda_o_sg():
    con = banco()
    ex, g = novo(con=con)
    sg0 = g.sg
    eid = g.propor_subida_sg("x")
    assert g.responder_proposta(eid, False, g.operacao_id, D("50000")) == "recusada" and g.sg == sg0
    eid = g.propor_subida_sg("y")
    assert g.responder_proposta(eid, True, g.operacao_id + 1, D("50000")).startswith("rejeitado")   # outra operação
    assert g.responder_proposta(eid, True, g.operacao_id, D("70000")).startswith("rejeitado")       # preço já passou
    assert g.sg == sg0 and g.proposta_sg is None


def test_agressiva_persiste_marco_e_proposta():
    con = banco()
    ex, g = novo(con=con)
    g.tick(D("52500")); eid = g.propor_subida_sg("x"); g.salvar()
    g2 = Agressivo.restaurar(PaperExchange.carregar(con, [REGRAS]), con, "BTCUSDT")
    assert g2.marco == 1 and g2.sl == g.sl and g2.proposta_sg["evento_id"] == eid and g2.proposta_sg["novo_sg"] == g.proposta_sg["novo_sg"]


# ---------- pausa e comandos ----------
def test_pausa_cancela_ordens_abertas_e_retomar_recria():
    con = banco()
    ex, g = novo(Conservador, con=con)
    usdt0, btc0 = ex.saldo("USDT"), ex.saldo("BTC")
    g.pausar()
    assert ex.ordens_abertas() == [] and sum(1 for n in g.niveis.values() if n.pend) == 6 and g.invariante_ok()
    assert ex.saldo("USDT") > usdt0 and ex.saldo("BTC") > btc0                  # tudo liberado, nada comprado/vendido
    n_exec = len(ex.execucoes)
    g.tick(D("52500")); g.tick(D("47000"))                                      # mercado passa pelos degraus pausado
    assert len(ex.execucoes) == n_exec and g.estado == gb.OPERANDO              # nada executou
    g.tick(D("30000")); assert g.estado == gb.PAUSADO_SL                        # o SL continua valendo
    ex, g = novo(Conservador, con=con)
    g.pausar(); g.retomar_criacao(); g.ao_preco(D("50000"))
    assert len(ex.ordens_abertas()) == 6 and not any(n.pend for n in g.niveis.values()) and g.invariante_ok()


def test_pausa_com_ordem_parcial_gera_a_oposta_pendente_so_da_parte_executada():
    con = banco()
    ex, g = novo(Conservador, con=con)
    venda = next(o for o in ex.ordens_abertas() if o.degrau == 1)
    ex._precos["BTCUSDT"] = D("52500")
    g.processar([ex.executar_parcial(venda.id, D("0.04"))])
    btc_robo = g.base_robo
    g.pausar()
    assert ex.ordens_abertas() == [] and g.invariante_ok()
    assert g.niveis[0].pend and g.niveis[0].pend["lado"] == "BUY"              # recompra do que foi vendido, pendente
    assert g.niveis[1].ordem is None and g.niveis[1].pend is None             # o resto da venda foi cancelado
    g.retomar_criacao(); g.ao_preco(D("52500"))
    assert g.niveis[0].lado == "BUY" and g.invariante_ok()
    assert g.base_robo == btc_robo


def test_comando_do_app_pausa_mesmo_sem_ticks_e_marca_aplicado_na_mesma_transacao():
    con = banco()
    ex, g = novo(Conservador, con=con)
    cid = comandos.inserir(con, "pausar", "telegram", operacao=g.operacao_id)
    assert comandos.consumir(g, D("50000")) == 1 and g.pausado
    c = con.execute("SELECT aplicado_ms, resultado FROM comandos WHERE id=?", (cid,)).fetchone()
    assert c["aplicado_ms"] and c["resultado"] == "ok"
    assert comandos.consumir(g, D("50000")) == 0                            # não repete
    assert Conservador.restaurar(PaperExchange.carregar(con, [REGRAS]), con, "BTCUSDT").pausado


def test_comando_de_operacao_antiga_e_rejeitado_com_aviso():
    con = banco()
    ex, g = novo(Conservador, con=con)
    comandos.inserir(con, "pausar", "app", operacao=g.operacao_id + 5)
    comandos.consumir(g, D("50000"))
    assert not g.pausado
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='comando_rejeitado'").fetchone()[0] == 1
    with pytest.raises(ValueError):
        comandos.inserir(con, "vender_tudo", "app")


def test_api_insere_comando_enquanto_o_motor_roda(tmp_path):
    caminho = str(tmp_path / "c.db")
    con = database.conectar(caminho); database.iniciar(con)
    ex, g = novo(Conservador, con=con)
    api = database.conectar(caminho)                                        # outra conexão, como a API
    g.tick(D("52500"))
    comandos.inserir(api, "pausar", "app", operacao=g.operacao_id)
    g.tick(D("50000"))                                                      # motor continua escrevendo
    assert comandos.consumir(g, D("50000")) == 1 and g.pausado


def test_aprovar_sg_pelo_comando():
    con = banco()
    ex, g = novo(con=con)
    eid = g.propor_subida_sg("ok"); sg0 = g.sg
    comandos.inserir(con, "aprovar_sg", "app", evento_id=eid, operacao=g.operacao_id)
    comandos.consumir(g, D("50000"))
    assert g.sg > sg0


# ---------- vender mesmo assim ----------
def _ate_o_sg_com_total_negativo(con, ambos=False):
    """Operação no azul (12 ciclos) e total acumulado no vermelho; SG logo acima de +1, então o robô ainda tem moeda."""
    ex, g = novo(Conservador, con=con, converter_lucro=True, sg=D("53000"))
    for p in ("52500", "50000") * 12: g.tick(D(p))
    g.quote_total0 += D(8000)                    # perdas de operações anteriores (só no total)
    if ambos:
        g.quote0 += D(8000)                      # operação também negativa
    g.tick(D("53100"))
    return ex, g


def test_vender_mesmo_assim_quando_so_um_numero_e_positivo():
    con = banco()
    ex, g = _ate_o_sg_com_total_negativo(con)
    r = g.resultado_sg
    assert g.estado == gb.ENCERRADO_SG and r["lucro_vendido"] == 0
    b = r["conversao_bloqueada"]
    assert b["lucro_operacao"] > 0 > b["lucro_total"]
    assert "bloqueada" in con.execute("SELECT mensagem FROM events WHERE tipo='stop_gain'").fetchone()[0]
    o = g.opcao_vender_mesmo_assim()
    assert o["viavel"] is True and o["qtd"] > 0 and o["qtd"] <= g.base_robo
    with pytest.raises(ErroOrdem):
        g.vender_mesmo_assim(confirmado=False)                 # robô nunca vende sozinho
    antes = g.base_robo
    g.vender_mesmo_assim(confirmado=True)
    assert g.resultado_sg["lucro_vendido"] == o["qtd"] and g.base_robo == antes - o["qtd"]


def test_vender_mesmo_assim_nao_e_viavel_se_os_dois_numeros_sao_negativos():
    con = banco()
    ex, g = _ate_o_sg_com_total_negativo(con, ambos=True)
    assert g.resultado_sg["conversao_bloqueada"] and g.opcao_vender_mesmo_assim()["viavel"] is False
    with pytest.raises(ErroOrdem):
        g.vender_mesmo_assim(confirmado=True)


# ---------- central de avisos + Telegram ----------
import asyncio
import httpx
from backend.notifications import central
from backend.notifications.telegram import Telegram

TOKEN, CHAT = "123456:SEGREDO-DO-TOKEN", "777"


def tg_falso(con_chamadas, falhar=False, erro=None, status=500, n_erros=None):
    """Telegram de mentira: guarda cada chamada (metodo, corpo)."""
    restantes = {"n": n_erros}
    def tratar(req):
        if erro and (restantes["n"] is None or restantes["n"] > 0):
            if restantes["n"] is not None:
                restantes["n"] -= 1
            raise erro(f"falha em {req.url}")           # o texto do erro real traz a URL (com o token)
        corpo = json.loads(req.content)
        metodo = str(req.url).rsplit("/", 1)[1]
        con_chamadas.append((metodo, corpo))
        if falhar:
            return httpx.Response(status, json={"ok": False, "parameters": {"retry_after": 7}})
        return httpx.Response(200, json={"ok": True, "result": [] if metodo == "getUpdates" else {"message_id": 1}})
    return Telegram(TOKEN, CHAT, httpx.AsyncClient(transport=httpx.MockTransport(tratar)), espera_base=0.0)


def evento(con, nivel, tipo, msg="x"):
    import time
    con.execute("INSERT INTO events (tempo_ms, nivel, tipo, mensagem) VALUES (?,?,?,?)", (int(time.time() * 1000), nivel, tipo, msg)); con.commit()


def test_roteamento_por_nivel_do_usuario_e_alta_forte_sempre():
    con = banco()
    for n, t in [("critico", "stop_loss"), ("importante", "stop_gain"), ("informativo", "ordem_executada"), ("informativo", "alta_forte")]:
        evento(con, n, t)
    central.rotear(con)
    est = {r["tipo"]: r["telegram_estado"] for r in con.execute("SELECT tipo, telegram_estado FROM events")}
    assert est == {"stop_loss": "pendente", "stop_gain": "pendente", "ordem_executada": "ignorada", "alta_forte": "pendente"}
    central.definir_niveis_telegram(con, ["critico"])
    evento(con, "importante", "outro"); central.rotear(con)
    assert con.execute("SELECT telegram_estado FROM events WHERE tipo='outro'").fetchone()[0] == "ignorada"
    with pytest.raises(ValueError):
        central.definir_niveis_telegram(con, ["urgente"])


def test_envio_telegram_so_para_o_chat_certo_e_botao_so_pausar():
    con = banco(); ch = []
    evento(con, "importante", "alta_forte", "Alta forte: considere SPQVJ"); evento(con, "critico", "stop_loss", "SL")
    central.rotear(con)
    assert asyncio.run(tg_falso(ch).enviar_pendentes(con)) == 2
    com_botao = [c for m, c in ch if "reply_markup" in c]
    assert len(com_botao) == 1 and com_botao[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "pausar"
    assert all(c["chat_id"] == CHAT for _, c in ch)
    assert {r[0] for r in con.execute("SELECT telegram_estado FROM events")} == {"enviada"}


def test_queda_de_rede_nao_perde_avisos_e_envia_quando_volta():
    con = banco(); ch = []
    evento(con, "critico", "feed_sem_dados", "Sem dados"); central.rotear(con)
    tg = tg_falso(ch, erro=httpx.ConnectError, n_erros=4)               # a rede cai por 4 tentativas e volta
    for _ in range(8):
        asyncio.run(tg.enviar_pendentes(con))
    r = con.execute("SELECT telegram_estado, tentativas FROM events").fetchone()
    assert (r[0], r[1]) == ("enviada", 0)                                # queda de rede não gasta tentativa


def test_erro_http_conta_tentativas_e_desiste_sem_travar_nem_vazar_token(capsys):
    con = banco(); ch = []
    evento(con, "critico", "stop_loss"); central.rotear(con)
    tg = tg_falso(ch, falhar=True, status=403)                          # bot bloqueado: erro permanente
    for _ in range(6):
        asyncio.run(tg.enviar_pendentes(con))
    assert tuple(con.execute("SELECT telegram_estado, tentativas FROM events").fetchone()) == ("falhou", 5)
    assert TOKEN not in str(tg.ultimo_erro) and TOKEN not in json.dumps([dict(r) for r in con.execute("SELECT * FROM events")])
    assert TOKEN not in capsys.readouterr().out
    tg2 = tg_falso([], erro=httpx.ConnectError)
    evento(con, "critico", "x"); central.rotear(con); asyncio.run(tg2.enviar_pendentes(con))
    assert TOKEN not in str(tg2.ultimo_erro)


def test_limite_429_espera_e_aviso_velho_mostra_a_hora_e_desiste_depois_de_24h():
    con = banco(); ch = []
    import time
    evento(con, "critico", "a"); central.rotear(con)
    tg = tg_falso(ch, falhar=True, status=429)
    asyncio.run(tg.enviar_pendentes(con))
    assert tg._pausado_ate - time.monotonic() > 5                       # respeitou o retry_after
    assert con.execute("SELECT tentativas FROM events").fetchone()[0] == 0
    con.execute("UPDATE events SET tempo_ms=? WHERE tipo='a'", (int(time.time() * 1000) - 10 * 60 * 1000,)); con.commit()
    ch2 = []; asyncio.run(tg_falso(ch2).enviar_pendentes(con))
    assert ch2[0][1]["text"].startswith("[")                            # "[HH:MM] ..." (saiu atrasado)
    evento(con, "critico", "b"); central.rotear(con)
    con.execute("UPDATE events SET tempo_ms=? WHERE tipo='b'", (int(time.time() * 1000) - 25 * 3600 * 1000,)); con.commit()
    asyncio.run(tg_falso([]).enviar_pendentes(con))
    assert con.execute("SELECT telegram_estado FROM events WHERE tipo='b'").fetchone()[0] == "falhou"


def test_token_nao_aparece_nem_no_log_do_httpx(caplog):
    import logging
    caplog.set_level(logging.INFO)
    con = banco(); evento(con, "critico", "stop_loss"); central.rotear(con)
    async def t():
        tg = Telegram(TOKEN, CHAT, httpx.AsyncClient(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"ok": True, "result": {}}))))
        await tg.enviar_pendentes(con)
    asyncio.run(t())
    assert TOKEN not in caplog.text


def update(uid, dado, de=CHAT, chat=CHAT):
    return {"update_id": uid, "callback_query": {"id": f"cb{uid}", "from": {"id": int(de)}, "data": dado,
                                                 "message": {"chat": {"id": int(chat)}}}}


def test_pausar_exige_confirmacao_uso_unico_e_chat_autorizado():
    con = banco(); ch = []
    ex, g = novo(Conservador, con=con); g.salvar()
    tg = tg_falso(ch)
    asyncio.run(tg.processar_update(con, update(1, "pausar", de="999", chat="999")))     # intruso: nada acontece
    assert ch == [] and con.execute("SELECT COUNT(*) FROM comandos").fetchone()[0] == 0
    asyncio.run(tg.processar_update(con, update(2, "pausar")))                          # 1º toque só pede confirmação
    assert con.execute("SELECT COUNT(*) FROM comandos").fetchone()[0] == 0
    texto = next(c for m, c in ch if m == "sendMessage")
    assert "canceladas" in texto["text"] and "retomar no app" in texto["text"]           # avisa o que a pausa faz
    nonce = texto["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    asyncio.run(tg.processar_update(con, update(3, f"ok:{nonce}", de="999")))           # intruso tentando confirmar
    assert con.execute("SELECT COUNT(*) FROM comandos").fetchone()[0] == 0
    asyncio.run(tg.processar_update(con, update(4, f"ok:{nonce}")))
    assert con.execute("SELECT tipo, origem FROM comandos").fetchall()[0][:] == ("pausar", "telegram")
    asyncio.run(tg.processar_update(con, update(5, f"ok:{nonce}")))                     # repetir não pausa de novo
    assert con.execute("SELECT COUNT(*) FROM comandos").fetchone()[0] == 1
    comandos.consumir(g, D("50000")); assert g.pausado


def test_confirmacao_vencida_nao_pausa():
    con = banco(); ch = []
    tg = tg_falso(ch)
    asyncio.run(tg.processar_update(con, update(1, "pausar")))
    nonce = next(c for m, c in ch if m == "sendMessage")["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    con.execute("UPDATE settings SET valor=? WHERE chave='tg_nonce'", (f"{nonce}|1",)); con.commit()   # venceu em 1970
    asyncio.run(tg.processar_update(con, update(2, f"ok:{nonce}")))
    assert con.execute("SELECT COUNT(*) FROM comandos").fetchone()[0] == 0


def test_polling_guarda_offset_e_nao_repete_toques():
    con = banco(); ch = []
    chamadas = {"n": 0}
    def tratar(req):
        corpo = json.loads(req.content); metodo = str(req.url).rsplit("/", 1)[1]
        ch.append((metodo, corpo))
        if metodo == "getUpdates":
            chamadas["n"] += 1
            res = [update(10, "pausar")] if chamadas["n"] == 1 else []
            return httpx.Response(200, json={"ok": True, "result": res})
        return httpx.Response(200, json={"ok": True, "result": {}})
    tg = Telegram(TOKEN, CHAT, httpx.AsyncClient(transport=httpx.MockTransport(tratar)))
    async def t():
        k = asyncio.create_task(tg.polling(con, pausa_s=0.01)); await asyncio.sleep(0.3); k.cancel()
    asyncio.run(t())
    gets = [c for m, c in ch if m == "getUpdates"]
    assert gets[0]["offset"] == 0 and gets[1]["offset"] == 11 and gets[0]["allowed_updates"] == ["callback_query"]


# ---------- API ----------
def test_api_lista_avisos_insere_comando_e_valida(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import config
    from backend.api.main import app
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "api.db"))
    c = TestClient(app)
    con = database.conectar(str(tmp_path / "api.db")); database.iniciar(con)
    evento(con, "critico", "stop_loss", "SL tocado")
    r = c.get("/notificacoes").json()
    assert r[0]["tipo"] == "stop_loss" and r[0]["lida"] == 0
    c.post(f"/notificacoes/{r[0]['id']}/lida")
    assert c.get("/notificacoes", params={"nao_lidas": True}).json() == []
    assert c.post("/comandos", json={"tipo": "pausar", "operacao": 0}).status_code == 200
    assert c.post("/comandos", json={"tipo": "vender_tudo"}).status_code == 422
    assert c.put("/config/telegram-niveis", json={"niveis": ["critico"]}).status_code == 200
    assert c.get("/config/telegram-niveis").json() == {"niveis": ["critico"]}
    assert c.put("/config/telegram-niveis", json={"niveis": ["xx"]}).status_code == 422


def test_config_nao_mostra_o_token_no_repr(monkeypatch):
    from backend import config
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    assert TOKEN not in repr(config.carregar())


def test_servico_executa_comando_sem_feed_e_roteia_avisos(tmp_path):
    """Com o feed fora do ar não há tiques: o comando 'pausar' ainda precisa valer."""
    from backend.engine.servico import servir
    caminho = str(tmp_path / "s.db")
    con = database.conectar(caminho); database.iniciar(con)
    ex, g = novo(Conservador, con=con)
    class FeedMudo:
        reconexoes, ultimo_erro_callback = 0, None
        def atualizado(self): return False
        async def rodar(self): await asyncio.sleep(3600)
    ch = []; tg = tg_falso(ch)
    comandos.inserir(database.conectar(caminho), "pausar", "app", operacao=g.operacao_id)
    async def t():
        k = asyncio.create_task(servir(g, FeedMudo(), tg, cmd_s=0.05, despacho_s=0.05, monitor_s=0.05))
        await asyncio.sleep(0.6); k.cancel()
        try: await k
        except asyncio.CancelledError: pass
    asyncio.run(t())
    assert g.pausado
    tipos = {r[0] for r in con.execute("SELECT tipo FROM events")}
    assert {"feed_sem_dados", "robo_pausado"} <= tipos
    enviados = [c["text"] for m, c in ch if m == "sendMessage"]
    assert any("Sem dados" in x for x in enviados)


# ---------- avisos de conexão, laços e guardas ----------
def test_feed_reconectou_so_quando_o_feed_volta_de_verdade():
    from backend.engine.servico import servir
    con = banco()
    ex, g = novo(Conservador, con=con)
    class Feed:
        reconexoes, ultimo_erro_callback, ok = 3, None, True       # reconexoes já subiu, mas o feed continua fora
        def atualizado(self): return self.ok
        async def rodar(self): await asyncio.sleep(3600)
    f = Feed()
    tipos = lambda: [r[0] for r in con.execute("SELECT tipo FROM events WHERE tipo LIKE 'feed_%' ORDER BY id")]
    async def t():
        k = asyncio.create_task(servir(g, f, None, cmd_s=9, despacho_s=9, monitor_s=0.05))
        await asyncio.sleep(0.2); f.ok = False
        await asyncio.sleep(0.3)
        assert tipos() == ["feed_sem_dados"]                       # fora do ar: só o aviso de queda
        await asyncio.sleep(0.3)
        assert tipos() == ["feed_sem_dados"]                       # continua fora: nada de "voltou"
        f.ok = True
        await asyncio.sleep(0.3); k.cancel()
        try: await k
        except asyncio.CancelledError: pass
    asyncio.run(t())
    assert tipos() == ["feed_sem_dados", "feed_reconectou"]
    assert "voltou após" in con.execute("SELECT mensagem FROM events WHERE tipo='feed_reconectou'").fetchone()[0]


def test_erro_inesperado_num_comando_nao_repete_e_vira_aviso(monkeypatch):
    con = banco()
    ex, g = novo(Conservador, con=con)
    monkeypatch.setattr(g, "pausar", lambda: (_ for _ in ()).throw(RuntimeError("bug")))
    comandos.inserir(con, "pausar", "app", operacao=g.operacao_id)
    assert comandos.consumir(g, D("50000")) == 1
    assert con.execute("SELECT resultado FROM comandos").fetchone()[0] == "falhou: RuntimeError"
    assert comandos.consumir(g, D("50000")) == 0                    # não tenta de novo
    assert con.execute("SELECT nivel FROM events WHERE tipo='erro_interno'").fetchone()[0] == "critico"


def test_laco_de_fundo_com_erro_avisa_uma_vez_so():
    from backend.engine.servico import servir
    con = banco()
    ex, g = novo(Conservador, con=con)
    class Quebrado:
        reconexoes, ultimo_erro_callback = 0, None
        def atualizado(self): raise KeyError("x")                    # o monitor vai falhar a cada rodada
        async def rodar(self): await asyncio.sleep(3600)
    async def t():
        k = asyncio.create_task(servir(g, Quebrado(), None, cmd_s=9, despacho_s=9, monitor_s=0.03))
        await asyncio.sleep(0.4); k.cancel()
        try: await k
        except asyncio.CancelledError: pass
    asyncio.run(t())
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='erro_interno'").fetchone()[0] == 1


def test_comandos_que_usam_o_preco_exigem_operacao_e_dados_frescos():
    con = banco()
    ex = PaperExchange({"BTC": D("0.3"), "USDT": D("20000")}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    g = Agressivo(ex, "BTCUSDT", D("0.3"), D("20000"), con=con)
    g.iniciar(D("50000"))
    for t in ("decidir", "vender_mesmo_assim", "aprovar_sg", "recusar_sg"):
        with pytest.raises(ValueError):
            comandos.inserir(con, t, "app")                          # sem operação: recusado
    eid = g.propor_subida_sg("x"); sg0 = g.sg
    g.dados_ok = lambda: False
    comandos.inserir(con, "aprovar_sg", "app", evento_id=eid, operacao=g.operacao_id)
    comandos.consumir(g, D("50000"))
    assert g.sg == sg0 and con.execute("SELECT resultado FROM comandos").fetchone()[0] == "rejeitado: dados velhos"


def test_telegram_em_espera_nao_segura_o_banco_trancado(tmp_path):
    """Bug real (servidor): na espera após queda de rede, o envio deixava uma gravação aberta e o feed
    tomava 'database is locked'. Outra conexão tem que conseguir gravar enquanto o Telegram espera."""
    caminho = str(tmp_path / "l.db")
    con = database.conectar(caminho); database.iniciar(con)
    evento(con, "critico", "feed_sem_dados"); central.rotear(con)
    tg = tg_falso([], erro=httpx.ConnectError)
    tg.espera_base = 60.0
    asyncio.run(tg.enviar_pendentes(con))           # 1ª passada: rede cai e entra em espera
    asyncio.run(tg.enviar_pendentes(con))           # 2ª: ainda esperando (é a que deixava a gravação aberta)
    outra = database.conectar(caminho); outra.execute("PRAGMA busy_timeout=200")
    outra.execute("INSERT INTO settings VALUES ('x','1')"); outra.commit()   # falhava com 'database is locked'


def test_resultado_do_stop_gain_sobrevive_a_recarregar_do_banco():
    """A tela lê do banco: sem isto o cartão 'Vender mesmo assim' nunca aparece."""
    con = banco()
    ex, g = _ate_o_sg_com_total_negativo(con)
    g.salvar()
    g2 = Conservador.restaurar(ex, con, "BTCUSDT")
    assert g2.resultado_sg["conversao_bloqueada"]["lucro_total"] < 0
    o = g2.opcao_vender_mesmo_assim()
    assert o["viavel"] is True and o["qtd"] == g.opcao_vender_mesmo_assim()["qtd"]
