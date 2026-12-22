"""Fase 8 (backend): o robô roda ocioso e começa/para operações por comando."""
import asyncio
import json
from decimal import Decimal as D

import pytest

from backend.db import database
from backend.engine import comandos
from backend.engine.robo import Robo
from backend.engine.servico import servir
from backend.market import candles
from backend.market.candles import Vela
from backend.strategies import grid_base as gb

PEDIDO = {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "15000"}


def banco(preco="50000"):
    con = database.conectar(":memory:"); database.iniciar(con)
    candles.salvar(con, [Vela("BTCUSDT", "1m", 1_700_000_000_000, D(preco), D(preco), D(preco), D(preco), D(1), True)])
    return con


def pedir(con, robo, tipo="iniciar", dados=None, operacao=None):
    cid = comandos.inserir(con, tipo, "app", dados if dados is not None else PEDIDO, operacao=operacao)
    comandos.consumir(robo)
    return con.execute("SELECT resultado FROM comandos WHERE id=?", (cid,)).fetchone()[0]


def test_ocioso_tem_preco_do_banco_e_inicia_por_comando():
    con = banco()
    robo = Robo.carregar(con)
    assert robo.grid is None and robo.preco_atual() == D("50000")
    assert pedir(con, robo) == "ok"
    g = robo.grid
    assert g.estado == gb.OPERANDO and g.espaco == D("0.01") and len(g.ex.ordens_abertas()) == 6 and g.p0 == D("50000")
    assert Robo.carregar(con).grid.estado == gb.OPERANDO            # sobrevive a reiniciar o robô


@pytest.mark.parametrize("mudanca, esperado", [
    ({"estrategia": "xpto"}, "dados inválidos"), ({"espaco": "0.5"}, "fora do permitido"),
    ({"espaco": "0"}, "fora do permitido"), ({"qtd": "-1"}, "fora do permitido"), ({"usdt_reservado": "abc"}, "dados inválidos"),
    ({"simbolo": "ETHUSDT"}, "ainda não é suportado"), ({"qtd": "9"}, "insuficiente"),
    ({"espaco": "0.001"}, "Espaçamento"), ({"usdt_reservado": "100"}, "insuficiente")])
def test_validacao_no_motor_recusa_pedido_ruim(mudanca, esperado):
    con = banco(); robo = Robo.carregar(con)
    r = pedir(con, robo, dados={**PEDIDO, **mudanca})
    assert esperado in r and r.split(":")[0] in ("rejeitado", "falhou") and robo.grid is None


def test_so_simulacao_sem_dados_e_operacao_dupla_sao_recusados():
    con = banco()
    assert "só opera em simulação" in pedir(con, Robo.carregar(con, modo="real"))
    sem_preco = database.conectar(":memory:"); database.iniciar(sem_preco)
    assert "sem dados de mercado" in pedir(sem_preco, Robo.carregar(sem_preco))
    robo = Robo.carregar(con); robo.dados_ok = lambda: False
    assert "sem dados de mercado" in pedir(con, robo)
    robo.dados_ok = lambda: True
    assert pedir(con, robo) == "ok" and "já existe uma operação" in pedir(con, robo)


def test_comando_sem_operacao_e_recusado_e_parar_tudo_exige_operacao_certa():
    con = banco(); robo = Robo.carregar(con)
    assert pedir(con, robo, "pausar", {}) == "rejeitado: nenhuma operação em andamento"
    with pytest.raises(ValueError):
        comandos.inserir(con, "parar_tudo", "app")                  # sem operação: recusado na entrada
    pedir(con, robo)
    assert "operação antiga" in pedir(con, robo, "parar_tudo", {}, operacao=robo.grid.operacao_id + 5)
    assert robo.grid.estado == gb.OPERANDO


def test_parar_tudo_cancela_e_nova_operacao_mantem_o_acumulado_e_troca_de_estrategia():
    con = banco(); robo = Robo.carregar(con)
    pedir(con, robo)
    g = robo.grid
    g.tick(D("52500")); g.tick(D("50000")); g.salvar()
    ciclos, totais = g.ciclos_total(), (g.base_total0, g.quote_total0)
    assert pedir(con, robo, "parar_tudo", {}, operacao=g.operacao_id) == "ok"
    assert g.estado == gb.PARADO and g.ex.ordens_abertas() == []
    # nova operação, outra estratégia, mesma carteira
    assert pedir(con, robo, dados={**PEDIDO, "estrategia": "spqvj", "qtd": "0.2", "usdt_reservado": "9000"}) == "ok"
    n = robo.grid
    assert n.estrategia == "spqvj" and n is not g and n.estado == gb.OPERANDO
    assert n.ciclos_total() == ciclos and n.operacao_id == g.operacao_id + 1
    # o robô tinha vendido toda a moeda: os 0,2 BTC pedidos entram como aporte (capital, não lucro)
    assert (n.base_total0, n.quote_total0) == (totais[0] + D("0.19998"), totais[1])
    assert Robo.carregar(con).grid.estrategia == "spqvj"


def test_converter_lucro_vira_configuracao_e_vale_na_operacao():
    con = banco(); robo = Robo.carregar(con)
    assert pedir(con, robo, "converter_lucro", {"ligado": True}) == "ok"
    pedir(con, robo)
    assert robo.grid.converter_lucro is True
    pedir(con, robo, "converter_lucro", {"ligado": False})
    assert robo.grid.converter_lucro is False


def test_servir_ocioso_aplica_iniciar_e_nao_quebra_sem_grade():
    con = banco(); robo = Robo.carregar(con)
    class FeedParado:
        reconexoes, ultimo_erro_callback = 0, None
        def atualizado(self): return True
        async def rodar(self): await asyncio.sleep(3600)
    comandos.inserir(con, "iniciar", "app", PEDIDO)
    async def t():
        k = asyncio.create_task(servir(robo, FeedParado(), None, cmd_s=0.05, despacho_s=0.05, monitor_s=0.05))
        await asyncio.sleep(0.5); k.cancel()
        try: await k
        except asyncio.CancelledError: pass
    asyncio.run(t())
    assert robo.grid and robo.grid.estado == gb.OPERANDO
    assert con.execute("SELECT valor FROM settings WHERE chave='heartbeat'").fetchone()
    assert con.execute("SELECT COUNT(*) FROM events WHERE tipo='erro_interno'").fetchone()[0] == 0


def test_cancelar_recompra_limite():
    con = banco(); robo = Robo.carregar(con); pedir(con, robo)
    g = robo.grid
    assert "falhou" in pedir(con, robo, "cancelar_recompra", {}, operacao=g.operacao_id)       # não há recompra
    g.quote_total0 -= D(1000)                                  # simula USDT gerado pelas vendas
    g.estado = gb.ENCERRADO_SG
    g.decidir("recomprar_limite", D("50000"), confirmado=True)
    assert g.ordem_avulsa
    assert pedir(con, robo, "cancelar_recompra", {}, operacao=g.operacao_id) == "ok" and g.ordem_avulsa is None
