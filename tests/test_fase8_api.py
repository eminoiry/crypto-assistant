"""Fase 8 (backend): rotas que a tela usa."""
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.api import main
from backend.db import database
from backend.engine import comandos
from backend.engine.robo import Robo
from backend.market import candles
from backend.market.candles import Vela
from backend.portfolio import painel
from backend.strategies import grid_base as gb

PEDIDO = {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "15000"}


class SemRede:
    def get(self, *a, **k):
        raise ConnectionError


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    caminho = str(tmp_path / "a.db")
    monkeypatch.setenv("DB_PATH", caminho)
    monkeypatch.setattr(main, "_cotacao", painel.Cotacao(SemRede()))
    con = database.conectar(caminho); database.iniciar(con)
    candles.salvar(con, [Vela("BTCUSDT", "1m", 1_700_000_000_000, D(50000), D(50000), D(50000), D(50000), D(1), True)])
    return TestClient(main.app), con


def motor(con):
    """O que o motor faz num ciclo: lê o banco, aplica comandos."""
    robo = Robo.carregar(con)
    comandos.consumir(robo)
    return robo


def test_iniciar_valida_na_entrada_com_nome_do_campo():
    c = TestClient(main.app)
    for ruim, campo in (({"espaco": "0.5"}, "espaco"), ({"espaco": "0.001"}, "espaco"), ({"qtd": "0"}, "qtd"),
                        ({"estrategia": "x"}, "estrategia"), ({"usdt_reservado": "-5"}, "usdt_reservado"),
                        ({"simbolo": "ETHUSDT"}, "simbolo")):
        r = c.post("/operacao/iniciar", json={**PEDIDO, **ruim})
        assert r.status_code == 422 and campo in [x for e in r.json()["detail"] for x in e["loc"]], (ruim, r.json())
    assert c.post("/comandos", json={"tipo": "iniciar", "dados": PEDIDO}).status_code == 422


def test_fluxo_iniciar_pelo_app_motor_aplica_e_tela_acompanha(api):
    c, con = api
    cid = c.post("/operacao/iniciar", json=PEDIDO).json()["id"]
    assert c.get(f"/comandos/{cid}").json() == {"id": cid, "tipo": "iniciar", "aplicado": False, "resultado": None, "ok": False}
    motor(con)
    assert c.get(f"/comandos/{cid}").json()["ok"] is True
    e = c.get("/estado").json()
    assert e["grade"]["estado"] == "OPERANDO" and len(e["grade"]["niveis"]) == 6 and e["grade"]["p0"] == "50000"
    assert e["carteira"]["operacao"]["estrategia"] == "conservador" and e["mercado"]["preco"] == "50000"
    assert isinstance(e["grade"]["niveis"][0]["preco"], str) and e["decisao"] is None
    assert {x["id"] for x in e["estrategias"]} == {"conservador", "agressivo", "spqvj"}


def test_comando_montado_com_o_campo_da_api_e_aplicado_nao_rejeitado_como_antigo(api):
    """Armadilha: `operacoes` (contagem) = operacao_id + 1. A tela precisa usar `operacao_id`."""
    c, con = api
    c.post("/operacao/iniciar", json=PEDIDO); robo = motor(con)
    robo.grid.tick(D("40000")); robo.grid.salvar()                                   # toca o Stop-Loss
    e = c.get("/estado").json()
    assert e["grade"]["estado"] == gb.PAUSADO_SL and e["decisao"]["origem"] == gb.PAUSADO_SL
    assert {o["id"] for o in e["decisao"]["opcoes"]} >= {"manter", "vender", "recomprar_mercado", "reiniciar"}
    op = e["carteira"]["operacao"]["operacao_id"]
    assert e["carteira"]["operacao"]["operacoes"] == str(int(op) + 1) or e["carteira"]["operacao"]["operacoes"] == int(op) + 1
    cid = c.post("/comandos", json={"tipo": "decidir", "dados": {"opcao": "manter"}, "operacao": int(op)}).json()["id"]
    motor(con)
    assert c.get(f"/comandos/{cid}").json()["resultado"] == "ok"
    errado = c.post("/comandos", json={"tipo": "decidir", "dados": {"opcao": "manter"}, "operacao": int(op) + 1}).json()["id"]
    motor(con)
    assert "operação antiga" in c.get(f"/comandos/{errado}").json()["resultado"]


def test_sugestao_de_usdt_e_carteira_simulada(api):
    c, con = api
    assert c.get("/sugestao", params={"qtd": "0.3"}).json() == {"qtd": "0.3", "usdt_reservado": "15000", "espaco": "0.01", "aporte": {"btc": None, "usdt": None}}
    assert c.get("/sugestao").json() == {"qtd": "0.300", "usdt_reservado": "15000", "espaco": "0.01", "aporte": {"btc": None, "usdt": None}}   # 60% de 0,5 BTC
    assert c.get("/sugestao", params={"qtd": "0"}).status_code == 422
    assert c.put("/config/carteira-paper", json={"BTC": "1", "USDT": "30000"}).json() == {"BTC": "1", "USDT": "30000"}
    c.post("/operacao/iniciar", json={**PEDIDO, "qtd": "0.6", "usdt_reservado": "30000"}); motor(con)
    assert c.get("/estado").json()["grade"]["estado"] == "OPERANDO"
    assert c.put("/config/carteira-paper", json={"BTC": "2", "USDT": "1"}).status_code == 409   # depois de operar, não muda


def test_converter_lucro_e_estado_da_config(api):
    c, con = api
    assert c.get("/estado").json()["config"]["converter_lucro"] is False
    c.post("/comandos", json={"tipo": "converter_lucro", "dados": {"ligado": True}}); motor(con)
    assert c.get("/estado").json()["config"]["converter_lucro"] is True


def test_sem_cors_aberto_e_comando_inexistente_404(api):
    c, con = api
    r = c.post("/comandos", json={"tipo": "pausar", "operacao": 0}, headers={"Origin": "https://site-qualquer.com"})
    assert "access-control-allow-origin" not in r.headers
    assert c.get("/comandos/99999").status_code == 404


def test_inicio_denso_marcos_risco_historico_e_partes_do_ganho(api):
    c, con = api
    c.post("/operacao/iniciar", json=PEDIDO); robo = motor(con)
    robo.grid.tick(D("49000")); robo.grid.salvar()                       # executa a primeira compra da grade
    e = c.get("/estado").json()
    g = e["grade"]
    assert g["barra"]["sl"] < g["barra"]["preco"] < g["barra"]["sg"] and 0 < float(g["barra"]["pos"]) < 1
    assert float(g["proxima_compra"]["dist_pct"]) < 0 < float(g["proxima_venda"]["dist_pct"])
    assert e["risco"]["moeda_em_ordens_pct"] is not None and e["robo_detalhe"]["modo"] == "paper"
    op = e["carteira"]["operacao"]
    soma = D(op["partes"]["moeda"]) + D(op["partes"]["usdt_em_moeda"])
    assert abs(soma - D(op["ganho_em_moeda"]["total"])) < D("1e-18")     # as duas partes somam o ganho
    h = c.get("/historico").json()
    assert h and h[0]["lado"] in ("BUY", "SELL") and D(h[0]["valor"]) > 0
    assert c.get("/historico", params={"lado": "SELL"}).json() == [x for x in h if x["lado"] == "SELL"]
    assert c.get("/historico", params={"lado": "X"}).status_code == 422


def test_curva_do_ganho_uma_amostra_por_minuto(api):
    c, con = api
    painel.registrar_ganho(con, D("0.001"), D(50000), 1_000_000)
    painel.registrar_ganho(con, D("0.002"), D(50000), 1_030_000)         # menos de 60 s depois: ignorada
    painel.registrar_ganho(con, D("0.003"), D(50000), 1_060_000)
    con.commit()
    assert [p["ganho"] for p in c.get("/curva").json()] == ["0.001", "0.003"]


def test_lucro_da_grade_mais_flutuante_fecha_com_o_ganho_da_operacao(api):
    c, con = api
    c.post("/operacao/iniciar", json=PEDIDO); robo = motor(con)
    for preco in ("49000", "50500", "49000", "50500"):                  # compra e vende: fecha ciclos
        robo.grid.tick(D(preco)); robo.grid.salvar()
    op = c.get("/estado").json()["carteira"]["operacao"]
    assert op["ciclos"]["operacao_atual"] >= 1 and D(op["lucro_grade"]) > 0
    assert D(op["lucro_grade"]) + D(op["pnl_flutuante"]) == D(op["ganho_em_moeda"]["operacao_atual"])
    assert D(op["ganho_anteriores"]) == 0 and "ganho_anteriores" in op
    # reinicia a grade: o que vem de antes aparece à parte, e as três partes fecham com o número do cartão (o TOTAL)
    robo.grid.tick(D("40000")); robo.grid.salvar()                       # Stop-Loss: a operação para
    c.post("/comandos", json={"tipo": "decidir", "dados": {"opcao": "reiniciar"}, "operacao": int(op["operacao_id"])})
    robo = motor(con)
    robo.grid.tick(D("40000")); robo.grid.salvar()
    op = c.get("/estado").json()["carteira"]["operacao"]
    assert int(op["operacao_id"]) == 1 and D(op["ganho_anteriores"]) != 0
    assert D(op["lucro_grade"]) + D(op["pnl_flutuante"]) + D(op["ganho_anteriores"]) == D(op["ganho_em_moeda"]["total"])


def test_resposta_de_proposta_sg_conta_como_sucesso_para_a_tela(api):
    c, con = api
    c.post("/operacao/iniciar", json={**PEDIDO, "estrategia": "agressivo"}); robo = motor(con)
    eid = robo.grid.propor_subida_sg("teste"); robo.grid.salvar()
    cid = c.post("/comandos", json={"tipo": "recusar_sg", "operacao": int(robo.grid.operacao_id), "evento_id": eid}).json()["id"]
    motor(con)
    r = c.get(f"/comandos/{cid}").json()
    assert r["resultado"] == "recusada" and r["ok"] is True
