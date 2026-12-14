"""Fase 6: SPQVJ (2 compras, ordem-fantasma, volta ao Conservador sem zerar o acumulado)."""
import random
from decimal import Decimal as D

from backend.db import database
from backend.exchange.base import RegrasPar
from backend.exchange.paper import PaperExchange
from backend.strategies import ESTRATEGIAS, grid_base as gb
from backend.strategies.conservador import Conservador
from backend.strategies.spqvj import Spqvj

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def novo(con=None, btc="0.3", usdt="20000", **kw):
    ex = PaperExchange({"BTC": D(btc), "USDT": D(usdt)}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    g = Spqvj(ex, "BTCUSDT", D(btc), D(usdt), con=con, **kw)
    g.iniciar(D("50000"))
    return ex, g


def banco():
    con = database.conectar(":memory:"); database.iniciar(con); return con


def conta(ex):
    """O que a exchange tem MENOS o que o robô diz ter (o resto da conta): tem que ficar constante."""
    return (ex.saldo("BTC") + ex.saldo_preso("BTC"), ex.saldo("USDT") + ex.saldo_preso("USDT"))


def folga(ex, g):
    b, u = conta(ex)
    return (b - g.base_robo, u - g.quote_robo)


def abertas(ex):
    return sorted((o.lado, o.preco) for o in ex.ordens_abertas())


def test_comeca_com_so_duas_compras_e_sem_stops():
    ex, g = novo()
    assert [o.lado for o in ex.ordens_abertas()] == ["BUY", "BUY"]
    assert sorted(o.preco for o in ex.ordens_abertas()) == [g._preco(-2, "BUY"), g._preco(-1, "BUY")]
    assert g.estrategia == "spqvj" and g.sl == 0 and g.sg > D(10) ** 9 and g.invariante_ok()
    assert g.base_robo == D("0.3")                              # a moeda fica parada, sem vendas


def test_fantasma_reposiciona_cancelando_antes_de_criar():
    con = banco()
    ex, g = novo(con=con)
    f0 = folga(ex, g)
    g.tick(D("52500"))                                          # toca a ordem-fantasma (+1)
    assert g.p0 == D("52500") and g.estado == gb.OPERANDO and g.modo == "spqvj"
    assert abertas(ex) == [("BUY", g._preco(-2, "BUY")), ("BUY", g._preco(-1, "BUY"))] and len(ex.ordens_abertas()) == 2
    assert g._preco(-1, "BUY") == D("50000") and g.invariante_ok() and folga(ex, g) == f0
    assert "spqvj_reposicionou" in {r[0] for r in con.execute("SELECT tipo FROM events")}


def test_salto_grande_sobe_varios_degraus_de_uma_vez():
    ex, g = novo()
    g.tick(D("55500"))                                          # passou +1 (52500) e +2 (55125)
    assert g.p0 == D("55125") and len(ex.ordens_abertas()) == 2 and g.modo == "spqvj"


def test_compra_menos_1_executada_fica_e_nao_cria_venda():
    ex, g = novo()
    g.tick(D("47600"))                                          # toca o -1 (47619.04)
    assert g.modo == "spqvj" and g.base_robo > D("0.3") and len(ex.ordens_abertas()) == 1
    assert all(o.lado == "BUY" for o in ex.ordens_abertas()) and g.invariante_ok()
    f0 = folga(ex, g)
    g.tick(D("52500"))                                          # sobe: só o -2 estava aberto
    assert len(ex.ordens_abertas()) == 2 and g.p0 == D("52500") and folga(ex, g) == f0


def test_toque_no_menos_2_volta_ao_conservador_sem_zerar_o_acumulado():
    con = banco()
    ex, g = novo(con=con)
    g.tick(D("47600")); antes_base = g.base_robo
    total0 = (g.base_total0, g.quote_total0)
    f0 = folga(ex, g)
    g.tick(D("45300"))                                          # toca o -2 (45351.46)
    assert g.modo == "conservador" and g.estrategia == "conservador" and g.estado == gb.OPERANDO
    assert g.p0 == D("45300") and len(ex.ordens_abertas()) == 6 and g.invariante_ok()
    assert sorted({o.lado for o in ex.ordens_abertas()}) == ["BUY", "SELL"]
    assert (g.base_total0, g.quote_total0) == total0 and g.hist["operacoes"] == 1   # nada de zerar o acumulado
    assert g.operacao_id == 1 and folga(ex, g) == f0
    assert g.base_robo >= antes_base                            # a moeda do SPQVJ continua no robô
    tipos = {r[0] for r in con.execute("SELECT tipo FROM events")}
    assert "spqvj_para_conservador" in tipos
    ciclos0 = g.ciclos_total()
    for p in ("47600", "45300", "47600", "45300"):              # agora opera como Conservador (com vendas)
        g.tick(D(p))
    assert g.ciclos_total() > ciclos0 or any(o.lado == "SELL" for o in ex.ordens_abertas())


def test_comparacao_com_so_segurar_usa_sempre_a_carteira_da_primeira_operacao():
    ex, g = novo()
    g.tick(D("47600")); g.tick(D("45300"))
    p = D("45300")
    assert g.hist["operacoes"] == 1 and (g.base_total0, g.quote_total0) == (D("0.3"), D("20000"))
    assert g.lucro_total_em_moeda(p) == g.patrimonio_em_moeda(p) - (D("0.3") + D("20000") / p)


def test_sem_stop_gain_numa_alta_longa():
    ex, g = novo()
    p = D("50000")
    for _ in range(60):
        p = (p * D("1.01")).quantize(D("0.01")); g.tick(p)
        assert g.estado == gb.OPERANDO and g.modo == "spqvj" and g.invariante_ok() and len(ex.ordens_abertas()) == 2
    assert g.p0 > D("80000") and g.base_robo == D("0.3")        # subiu junto, sem vender nada


def test_troca_espera_dados_de_mercado_e_nao_perde_o_gatilho():
    ok = [False]
    ex, g = novo(dados_ok=lambda: True)
    g.dados_ok = lambda: ok[0]
    g.tick(D("45000"))                                          # toca o -2 com dados velhos
    assert g.modo == "spqvj" and g.troca_pendente and ex.ordens_abertas() == []
    ok[0] = True
    g.tick(D("45100"))
    assert g.modo == "conservador" and g.p0 == D("45100") and len(ex.ordens_abertas()) == 6


def test_sem_saldo_para_a_grade_conservadora_pede_decisao():
    con = banco()
    ex, g = novo(con=con, usdt="9300")                          # paga as 2 compras e sobram ~3 USDT
    g.tick(D("47600")); g.tick(D("45000"))
    assert g.estado == gb.PARADO and g.modo == "conservador" and ex.ordens_abertas() == []
    assert "spqvj_sem_saldo" in {r[0] for r in con.execute("SELECT tipo FROM events")}


def test_salvar_e_restaurar_no_meio_do_spqvj_e_depois_da_troca():
    con = banco()
    ex, g = novo(con=con)
    g.tick(D("52500")); g.salvar()
    g2 = ESTRATEGIAS["spqvj"].restaurar(ex, con, "BTCUSDT")
    assert isinstance(g2, Spqvj) and g2.modo == "spqvj" and g2.p0 == D("52500") and g2.q_compra == g.q_compra
    g2.tick(D("55200")); assert g2.p0 == D("55125") and len(ex.ordens_abertas()) == 2     # continua reposicionando
    g2.tick(D("52000")); g2.tick(D("49000")); assert g2.modo == "conservador"; g2.salvar()
    nome = con.execute("SELECT estrategia FROM bot_state").fetchone()[0]
    g3 = ESTRATEGIAS[nome].restaurar(ex, con, "BTCUSDT")
    assert nome == "conservador" and isinstance(g3, Conservador) and g3.invariante_ok() and g3.hist["operacoes"] == 1


def test_pausa_cancela_as_compras_e_retomar_recria():
    ex, g = novo()
    g.pausar()
    assert ex.ordens_abertas() == [] and g.invariante_ok()
    g.tick(D("53000"))                                          # sobe pausado: nada é criado
    assert ex.ordens_abertas() == []
    g.retomar_criacao(); g.tick(D("53000"))
    assert len(ex.ordens_abertas()) == 2 and g.invariante_ok()


def test_caminho_aleatorio_nunca_duplica_ordens_nem_cria_saldo():
    for semente in range(5):
        random.seed(semente)
        ex, g = novo(con=banco())
        f0, p = folga(ex, g), D("50000")
        for _ in range(500):
            p = (p * (1 + D(random.uniform(-0.012, 0.012)))).quantize(D("0.01"))
            g.tick(p)
            assert g.invariante_ok() or g.estado != gb.OPERANDO
            assert folga(ex, g) == f0 and ex.saldo("USDT") >= 0 and ex.saldo("BTC") >= 0
            assert len({(o.lado, o.preco) for o in ex.ordens_abertas()}) == len(ex.ordens_abertas())


def test_compra_parcial_cancelada_no_reposicionamento_guarda_a_moeda_ja_comprada():
    ex, g = novo()
    ordem = next(o for o in ex.ordens_abertas() if o.preco == g._preco(-1, "BUY"))
    ex._precos["BTCUSDT"] = D("47600")
    g.processar([ex.executar_parcial(ordem.id, D("0.04"))])
    comprado = g.base_robo
    assert comprado > D("0.3") and ex.ordem(ordem.id).status == "PARCIAL"
    f0 = folga(ex, g)
    g.tick(D("52500"))                                          # fantasma tocada com compra parcial aberta
    assert g.base_robo == comprado and g.p0 == D("52500") and len(ex.ordens_abertas()) == 2
    assert ex.ordem(ordem.id).status == "CANCELADA" and g.invariante_ok() and folga(ex, g) == f0


def test_pausado_quando_toca_o_menos_2_troca_e_deixa_a_grade_toda_pendente():
    ex, g = novo()
    g.pausar()
    g.tick(D("45000"))
    assert g.modo == "conservador" and g.p0 == D("45000") and ex.ordens_abertas() == []
    assert sum(1 for n in g.niveis.values() if n.pend) == 6 and g.invariante_ok()
    g.retomar_criacao(); g.tick(D("45000"))
    assert len(ex.ordens_abertas()) == 6
