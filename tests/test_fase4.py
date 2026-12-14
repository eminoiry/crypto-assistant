from decimal import Decimal as D
import pytest
from backend.db import database
from backend.exchange.base import RegrasPar, ErroOrdem
from backend.exchange.paper import PaperExchange
from backend.strategies.conservador import Conservador
from backend.strategies import grid_base as gb

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def novo(btc="0.3", usdt="20000", taxa="0.001", con=None, reservado=None, **kw):
    ex = PaperExchange({"BTC": D(btc), "USDT": D(usdt)}, [REGRAS], {"BTCUSDT": D("50000")}, D(taxa))
    g = Conservador(ex, "BTCUSDT", D(btc), D(reservado or usdt), con=con, **kw)
    g.iniciar(D("50000"))
    return ex, g


def test_inicio_tem_3_vendas_e_3_compras():
    ex, g = novo()
    lados = sorted((o.degrau, o.lado) for o in ex.ordens_abertas())
    assert lados == [(-3, "BUY"), (-2, "BUY"), (-1, "BUY"), (1, "SELL"), (2, "SELL"), (3, "SELL")]
    assert g.invariante_ok()
    assert g.sl < D("50000") * D("0.95") ** 3 and g.sg > D("50000") * D("1.05") ** 3


def test_espacamento_curto_e_bloqueado():
    with pytest.raises(ErroOrdem):
        novo(espaco=D("0.002"))


def test_sem_usdt_nao_inicia():
    with pytest.raises(ErroOrdem):
        novo(usdt="100")


def test_ciclo_completo_sobe_e_desce_sobra_moeda():
    ex, g = novo()
    base0 = g.moeda_total()
    g.tick(D("52500")); assert g.invariante_ok()    # vende +1, recompra em P0
    g.tick(D("50000")); assert g.invariante_ok()    # recompra executada
    assert g.ciclos == 1
    assert g.moeda_total() > base0                   # mais moeda que no início
    assert g.taxas["BTC"] > 0 and g.taxas["USDT"] > 0


def test_ordem_parcial_so_cria_oposta_quando_completa():
    ex, g = novo()
    venda = next(o for o in ex.ordens_abertas() if o.degrau == 1)
    ex._precos["BTCUSDT"] = D("52500")  # mercado subiu até o degrau
    e1 = ex.executar_parcial(venda.id, D("0.04"))
    g.processar([e1])
    assert g.niveis[0].ordem is None and g.niveis[1].ordem == venda.id   # ainda sem oposta
    e2 = ex.executar_parcial(venda.id, venda.quantidade - D("0.04"))
    g.processar([e2])
    assert g.niveis[0].lado == "BUY" and g.niveis[1].ordem is None
    assert g.invariante_ok()


def _venda_com_mercado_que_caiu(ex, g):
    """Venda em +1 executa; antes de o robô reagir o mercado cai abaixo de P0 -> recompra em P0 seria imediata."""
    execs = ex.definir_preco("BTCUSDT", D("52500"))
    ex._precos["BTCUSDT"] = D("49000")
    g.processar(execs)


def test_ordem_rejeitada_fica_pendente_e_tenta_de_novo():
    ex, g = novo()
    _venda_com_mercado_que_caiu(ex, g)
    assert g.niveis[0].pend and g.invariante_ok()
    g.tick(D("49500")); assert g.niveis[0].pend          # ainda abaixo do alvo? 50000 > 49500 -> rejeita de novo
    g.tick(D("50500"))                                   # mercado acima de P0: agora a compra em P0 é válida
    assert g.niveis[0].pend is None and g.niveis[0].ordem and g.invariante_ok()


def test_dados_velhos_nao_criam_ordens():
    ok = [True]
    ex, g = novo(dados_ok=lambda: ok[0])
    _venda_com_mercado_que_caiu(ex, g)
    ok[0] = False
    g.tick(D("50500"))
    assert g.niveis[0].pend and g.niveis[0].ordem is None
    ok[0] = True
    g.tick(D("50500")); assert g.niveis[0].pend is None and g.niveis[0].ordem


def test_stop_loss_pausa_e_nao_vende():
    ex, g = novo()
    btc = ex.saldo("BTC") + ex.saldo_preso("BTC")
    g.tick(D("40000"))
    assert g.estado == gb.PAUSADO_SL and ex.ordens_abertas() == []
    n = len(ex.execucoes)
    g.tick(D("30000"))
    assert ex.ordens_abertas() == [] and len(ex.execucoes) == n    # nada novo, nem venda a mercado
    assert not any(e.lado == "SELL" for e in ex.execucoes[n:])


def test_parar_tudo_cancela():
    ex, g = novo()
    g.parar_tudo()
    assert g.estado == gb.PARADO and ex.ordens_abertas() == []


def test_reinicio_no_meio_da_operacao_da_mesmo_resultado():
    caminho = ":memory:"
    precos = [D(x) for x in "52500 50000 47600 50000 52500 55125 52000 49000 50000".split()]
    # execução contínua
    ex1, g1 = novo()
    for p in precos: g1.tick(p)
    # execução com "reinício" no meio
    con = database.conectar(caminho); database.iniciar(con)
    ex2, g2 = novo(con=con)
    for p in precos[:4]: g2.tick(p)
    g2.salvar()
    ex3 = PaperExchange.carregar(con, [REGRAS])
    g3 = Conservador.restaurar(ex3, con, "BTCUSDT")
    for p in precos[4:]: g3.tick(p)
    for m in ("BTC", "USDT"):
        assert (ex3.saldo(m), ex3.saldo_preso(m)) == (ex1.saldo(m), ex1.saldo_preso(m))
    assert g3.ciclos == g1.ciclos and g3.estado == g1.estado


def test_contabilidade_grava_ordens_fills_e_eventos():
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo(con=con)
    g.tick(D("52500"))
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] >= 7
    f = con.execute("SELECT moeda_taxa, taxa FROM fills").fetchone()
    assert f["moeda_taxa"] == "USDT" and D(f["taxa"]) > 0
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='operacao_iniciada'").fetchone()[0] == 1


def test_backtest_lateral_ganha_moeda_e_caminho_das_velas():
    from backend.market.candles import Vela
    from backend.engine import backtest
    def vela(i, o, h, l, c):
        return Vela("BTCUSDT", "1h", i, D(o), D(h), D(l), D(c), D(1))
    assert backtest.caminho(vela(0, 10, 12, 8, 11)) == [D(10), D(8), D(12), D(11)]   # alta: O L H C
    assert backtest.caminho(vela(0, 10, 12, 8, 9)) == [D(10), D(12), D(8), D(9)]     # baixa: O H L C
    # mercado lateral oscilando entre -6% e +6%: o grid deve fazer ciclos e sobrar moeda
    velas = [vela(i, 50000, 53000, 47000, 50000) for i in range(10)]
    r = backtest.rodar(velas, D("0.3"), D("20000"))
    assert r["ciclos"] >= 4 and r["ganho_vs_segurar_em_moeda"] > 0 and r["ganho_vs_tudo_em_moeda"] > 0


def test_runner_move_preco_e_salva():
    from backend.engine.runner import RunnerPaper
    from backend.market.candles import Vela
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo(con=con)
    r = RunnerPaper(g)
    r.ao_vela(Vela("BTCUSDT", "5m", 1, D(1), D(1), D(1), D("52500"), D(1)))   # outro intervalo: ignora
    assert g.ciclos == 0 and g.niveis[1].ordem
    r.ao_vela(Vela("BTCUSDT", "1m", 2, D(1), D(1), D(1), D("52500"), D(1)))
    assert g.niveis[0].lado == "BUY"
    assert Conservador.restaurar(PaperExchange.carregar(con, [REGRAS]), con, "BTCUSDT").niveis[0].lado == "BUY"


SUBIDA = ["52500", "55125", "57881", "60800"]
OSCILA = ["52500", "50000"] * 12   # 12 ciclos laterais


def test_usdt_reservado_insuficiente_bloqueia_mesmo_com_saldo_na_conta():
    with pytest.raises(ErroOrdem):
        novo(usdt="100000", reservado="5000")


def carteira_ok(ex, g, wallet_usdt, reservado, wallet_btc="0.3"):
    """O que o robô diz ter bate EXATAMENTE com a exchange; o resto do USDT da conta não se mexe."""
    assert ex.saldo("USDT") + ex.saldo_preso("USDT") - g.quote_robo == D(wallet_usdt) - D(reservado)
    assert ex.saldo("BTC") + ex.saldo_preso("BTC") - g.base_robo == D(wallet_btc) - g.base0
    assert g._quote_livre() >= 0


def test_robo_nunca_passa_do_usdt_reservado():
    ex, g = novo(usdt="100000", reservado="14000")
    for p in ["47000", "44000", "41000", "52500", "50000", "47000", "52500", "55125", "50000"]:
        g.tick(D(p))
        carteira_ok(ex, g, "100000", "14000")
        assert g.invariante_ok() or g.estado != gb.OPERANDO


def test_stop_gain_em_alta_forte_mostra_perda_e_nao_vende_nada():
    ex, g = novo()
    for p in SUBIDA: g.tick(D(p))
    assert g.estado == gb.ENCERRADO_SG and ex.ordens_abertas() == []
    assert g.resultado_sg["lucro_em_moeda"] < 0 and g.resultado_sg["lucro_vendido"] == 0
    assert round(g.resultado_sg["lucro_em_moeda"], 3) == D("-0.028")        # número mostrado ao usuário
    assert not any(e.lado == "SELL" and e.ordem_id.startswith("M") for e in ex.execucoes)


def test_converter_lucro_so_vende_se_lucro_positivo():
    ex, g = novo(converter_lucro=True)
    for p in SUBIDA: g.tick(D(p))
    assert g.resultado_sg["lucro_vendido"] == 0                              # lucro negativo: nada vendido
    ex, g = novo(converter_lucro=True)
    for p in OSCILA + SUBIDA: g.tick(D(p))
    r = g.resultado_sg
    assert r["lucro_em_moeda"] > 0 and r["lucro_vendido"] > 0 and r["lucro_vendido"] <= r["lucro_em_moeda"]


def test_decisao_exige_confirmacao_e_recompra_so_com_usdt_das_vendas():
    ex, g = novo()
    for p in SUBIDA: g.tick(D(p))
    preco = D("60800")
    ops = {o["id"]: o for o in g.opcoes_decisao(preco)}
    assert set(ops) == {"manter", "recomprar_mercado", "recomprar_limite", "reiniciar"}
    assert ops["recomprar_mercado"]["moeda_resultante"] > g.base_robo and ops["recomprar_mercado"]["custo_moeda"] > 0
    with pytest.raises(ErroOrdem):
        g.decidir("recomprar_mercado", preco)                                  # sem confirmar
    reservado = g.usdt_reservado
    g.decidir("recomprar_mercado", preco, confirmado=True)
    assert g.estado == gb.PARADO
    assert reservado <= g.quote_robo < reservado + preco * REGRAS.passo_qtd      # o USDT original continua lá


def test_sl_decisoes_vender_e_reiniciar():
    ex, g = novo()
    g.tick(D("40000"))
    assert "vender" in {o["id"] for o in g.opcoes_decisao(D("40000"))}
    g.decidir("vender", D("40000"), confirmado=True)
    assert g.base_robo == 0 and g.quote_robo > 20000 * D("0.99") - D("50")
    ex, g = novo()
    g.tick(D("40000"))
    op = {o["id"]: o for o in g.opcoes_decisao(D("40000"))}["reiniciar"]
    assert op["viavel"] is True                        # usa menos moeda: só a que o USDT do robô consegue pagar
    g.quote_robo = D(1)                                # sem USDT: não dá para montar a grade
    assert {o["id"]: o for o in g.opcoes_decisao(D("40000"))}["reiniciar"]["viavel"] is False
    with pytest.raises(ErroOrdem):
        g.decidir("reiniciar", D("40000"), confirmado=True)
    assert g.estado == gb.PAUSADO_SL                   # continua esperando a decisão
    ex, g = novo(usdt="50000", reservado="40000")
    g.tick(D("40000"))
    assert {o["id"]: o for o in g.opcoes_decisao(D("40000"))}["reiniciar"]["viavel"]
    g.decidir("reiniciar", D("40000"), confirmado=True)
    assert g.estado == gb.OPERANDO and g.p0 == D("40000") and g.invariante_ok()


def test_bug_duas_execucoes_no_mesmo_tique_sobem_e_descem():
    ex, g = novo()
    for p in ["52500", "50000", "55125"]: g.tick(D(p))     # sobe: vendas em +1 e +2 no mesmo tique
    assert g.invariante_ok() and g.niveis[0].lado == "BUY" and g.niveis[1].lado == "BUY"
    ex, g = novo()
    for p in ["47500", "50000", "45125"]: g.tick(D(p))     # desce: compras em -1 e -2 no mesmo tique
    assert g.invariante_ok() and g.niveis[0].lado == "SELL" and g.niveis[-1].lado == "SELL"


def test_recompra_limite_entra_na_contabilidade_e_no_banco():
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo(con=con)
    for p in SUBIDA: g.tick(D(p))
    g.decidir("recomprar_limite", D("60800"), confirmado=True)
    assert g.ordem_avulsa
    g.salvar()
    g2 = Conservador.restaurar(PaperExchange.carregar(con, [REGRAS]), con, "BTCUSDT")
    assert g2.ordem_avulsa == g.ordem_avulsa
    g2.tick(D("60000"))                                   # mercado cai até a ordem: executa
    assert g2.ordem_avulsa is None and g2.base_robo > 0
    carteira_ok(g2.ex, g2, "20000", "20000")


def test_pipeline_ao_vivo_feed_grava_move_o_grid_e_bloqueia_com_dados_velhos(tmp_path):
    import asyncio, json
    from backend.engine.runner import montar_paper
    from backend.market import candles
    from tests.test_fase3 import WsFalso
    caminho = str(tmp_path / "p.db")
    con = database.conectar(caminho); database.iniciar(con)
    ex, g = novo(con=con)
    msg = json.dumps({"data": {"e": "kline", "k": {"s": "BTCUSDT", "i": "1m", "t": 1, "o": "1", "h": "1",
                      "l": "1", "c": "52500", "v": "1", "x": True}}})
    feed = montar_paper(caminho, g, conectar=lambda url: WsFalso([msg]), sincronizar_fn=lambda *a: None)
    assert g.dados_ok() is False                       # nada recebido ainda: feed não está atualizado
    async def t():
        task = asyncio.create_task(feed.rodar()); await asyncio.sleep(0.2); task.cancel()
    asyncio.run(t())
    assert g.niveis[0].lado == "BUY" and g.invariante_ok()   # a vela moveu o grid
    assert g.dados_ok() is True and feed.ultimo_erro_callback is None
    assert len(candles.ler(con, "BTCUSDT", "1m")) == 1      # a vela ao vivo também foi gravada


def test_reiniciar_nao_zera_o_acumulado():
    ex, g = novo()
    for p in OSCILA[:6]: g.tick(D(p))                   # 3 ciclos
    g.tick(D("40000"))                                  # Stop-Loss
    ciclos_antes, taxas_antes = g.ciclos, dict(g.taxas)
    lucro_total_antes = g.lucro_total_em_moeda(D("40000"))
    assert ciclos_antes >= 1 and g.estado == gb.PAUSADO_SL
    g.decidir("reiniciar", D("40000"), confirmado=True)
    r = g.resumo(D("40000"))
    assert r["operacao_atual"]["ciclos"] == 0 and r["operacao_atual"]["taxas"] == {}      # operação nova
    assert r["total"]["ciclos"] == ciclos_antes and r["total"]["operacoes"] == 2          # acumulado intacto
    assert r["total"]["taxas"] == taxas_antes
    assert g.lucro_total_em_moeda(D("40000")) == lucro_total_antes                        # comparação não recomeça
    assert (g.base_total0, g.quote_total0) == (D("0.3"), D("20000"))
    g.tick(D("42000")); g.tick(D("40000"))                                                # nova operação gera ciclos
    assert g.resumo(D("40000"))["total"]["ciclos"] >= ciclos_antes
    # sobrevive a reinício do programa
    con = database.conectar(":memory:"); database.iniciar(con); g.con = con; g.salvar()
    g2 = Conservador.restaurar(PaperExchange.carregar(con, [REGRAS]), con, "BTCUSDT")
    assert g2.resumo(D("40000")) == g.resumo(D("40000"))


def test_alerta_alta_forte_durante_a_operacao_uma_vez():
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo(con=con)
    g.tick(D("52500")); g.tick(D("55125"))
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='alta_forte'").fetchone()[0] == 0   # ainda há venda
    g.tick(D("57900"))                                                                              # vendeu tudo
    ev = con.execute("SELECT nivel, mensagem FROM events WHERE tipo='alta_forte'").fetchall()
    assert len(ev) == 1 and ev[0]["nivel"] == "importante" and "SPQVJ" in ev[0]["mensagem"]
    assert g.estado == gb.OPERANDO                                                                  # antes do SG
    g.tick(D("58500"))
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='alta_forte'").fetchone()[0] == 1   # sem repetir


def test_backtest_continua_apos_sl_e_sg_sem_zerar_o_acumulado():
    from backend.market.candles import Vela
    from backend.engine import backtest
    def vela(i, o, h, l, c): return Vela("BTCUSDT", "1d", i, D(o), D(h), D(l), D(c), D(1))
    queda = [vela(0, 50000, 50500, 39000, 40000), vela(1, 40000, 41500, 38000, 41000)] \
        + [vela(i, 41000, 43000, 39500, 41000) for i in range(2, 8)]
    parar = backtest.rodar(queda, D("0.3"), D("20000"), apos_sl="parar")
    seguir = backtest.rodar(queda, D("0.3"), D("20000"), apos_sl="reiniciar")
    assert parar["reinicios"] == 0 and parar["parou_em_ms"] is not None
    assert seguir["reinicios"] >= 1 and seguir["ciclos"] >= parar["ciclos"]
    sobe = [vela(i, 50000 * 1.06 ** i, 50000 * 1.06 ** (i + 1), 50000 * 1.06 ** i, 50000 * 1.06 ** (i + 1)) for i in range(12)]
    r = backtest.rodar(sobe, D("0.3"), D("20000"), apos_sg="reiniciar")
    assert r["reinicios"] >= 1 and r["ganho_vs_segurar_em_moeda"] != 0


def _velas_1m(precos):
    from backend.market.candles import Vela
    return [Vela("BTCUSDT", "1m", i * 60000, D(a), D(max(a, b)), D(min(a, b)), D(b), D(1), True)
            for i, (a, b) in enumerate(zip(precos, precos[1:]), start=1)]


def test_retomada_apos_queda_do_robo_da_o_mesmo_resultado_de_nao_cair():
    from backend.engine.retomar import repor_perdidas
    velas = _velas_1m([50000, 52600, 50100, 47400, 47000, 50200, 55200, 52400, 49900, 52700, 50000])
    # robô que nunca caiu
    ex1, g1 = novo()
    for v in velas:
        for p in __import__("backend.engine.backtest", fromlist=["x"]).caminho(v): g1.tick(p)
    # robô que cai depois da 3ª vela e volta, repondo o que perdeu
    con = database.conectar(":memory:"); database.iniciar(con)
    ex2, g2 = novo(con=con)
    repor_perdidas(g2, velas[:3])
    del g2, ex2                                                                     # "PC desligou"
    ex3 = PaperExchange.carregar(con, [REGRAS])
    g3 = Conservador.restaurar(ex3, con, "BTCUSDT")
    n = repor_perdidas(g3, velas)                                                   # volta e repassa o resto
    assert n == len(velas) - 3 and g3.ultima_vela_ms == velas[-1].abertura_ms
    for m in ("BTC", "USDT"):
        assert (ex3.saldo(m), ex3.saldo_preso(m)) == (ex1.saldo(m), ex1.saldo_preso(m))
    assert g3.resumo(D(50000)) == g1.resumo(D(50000))
    assert repor_perdidas(g3, velas) == 0                                           # idempotente


def test_queda_de_conexao_no_meio_e_reconexao_continuam_o_grid(tmp_path):
    import asyncio, json
    from backend.engine.runner import montar_paper
    from tests.test_fase3 import WsFalso
    caminho = str(tmp_path / "q.db")
    con = database.conectar(caminho); database.iniciar(con)
    ex, g = novo(con=con)
    def msg(t, c): return json.dumps({"data": {"e": "kline", "k": {"s": "BTCUSDT", "i": "1m", "t": t, "o": "1",
                                      "h": "1", "l": "1", "c": c, "v": "1", "x": True}}})
    tentativas = []
    def conectar(url):
        tentativas.append(1)
        return WsFalso([msg(60000, "52500")], falha=True) if len(tentativas) == 1 else WsFalso([msg(120000, "50400")])
    feed = montar_paper(caminho, g, conectar=conectar, sincronizar_fn=lambda *a: None)
    async def t():
        task = asyncio.create_task(feed.rodar(espera_max_s=0.01)); await asyncio.sleep(1.6); task.cancel()
    asyncio.run(t())
    assert len(tentativas) >= 2 and feed.reconexoes >= 1 and g.ultima_vela_ms == 120000
    assert g.invariante_ok() and g.ciclos >= 0 and g.estado == gb.OPERANDO


def test_queda_de_conexao_repassa_a_vela_perdida_pelo_grid(tmp_path):
    import asyncio, json
    from backend.engine.runner import montar_paper
    from backend.market import candles
    from backend.market.candles import Vela
    from tests.test_fase3 import WsFalso
    caminho = str(tmp_path / "g.db")
    con = database.conectar(caminho); database.iniciar(con)
    ex, g = novo(con=con)
    def msg(t, c): return json.dumps({"data": {"e": "kline", "k": {"s": "BTCUSDT", "i": "1m", "t": t, "o": "1",
                                      "h": "1", "l": "1", "c": c, "v": "1", "x": True}}})
    def sinc(*a):   # "histórico" baixado ao reconectar: tem a vela que caiu até 47.000 durante a queda
        c2 = database.conectar(caminho)
        candles.salvar(c2, [Vela("BTCUSDT", "1m", 120000, D(52500), D(52500), D(47000), D(50000), D(1), True)])
        c2.close()
    n = []
    def conectar(url):
        n.append(1)
        return WsFalso([msg(60000, "52500")], falha=True) if len(n) == 1 else WsFalso([msg(180000, "50100")])
    feed = montar_paper(caminho, g, conectar=conectar, sincronizar_fn=sinc)
    async def t():
        task = asyncio.create_task(feed.rodar(espera_max_s=0.01)); await asyncio.sleep(1.8); task.cancel()
    asyncio.run(t())
    compras = [(e.preco, e.lado) for e in ex.execucoes if e.lado == "BUY"]
    assert any(p == D("47619.04") for p, _ in compras)          # a queda a 47.000 durante a desconexão executou a compra em -1
    assert feed.ultimo_erro_callback is None and g.invariante_ok()


def test_dados_velhos_bloqueiam_ordem_oposta_vinda_de_uma_execucao():
    ok = [True]
    ex, g = novo(dados_ok=lambda: ok[0])
    execs = ex.definir_preco("BTCUSDT", D("52500"))      # a venda em +1 executa
    ok[0] = False                                        # mas os dados de mercado ficaram velhos
    abertas = len(ex.ordens_abertas())
    g.processar(execs)
    assert g.niveis[0].pend and g.niveis[0].ordem is None and len(ex.ordens_abertas()) == abertas
    with pytest.raises(ErroOrdem):                       # nem iniciar com dados velhos
        novo(dados_ok=lambda: False)
