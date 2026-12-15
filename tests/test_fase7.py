"""Fase 7: painel de carteira (só leitura)."""
import json
from decimal import Decimal as D

import httpx

from backend.db import database
from backend.exchange.base import RegrasPar
from backend.exchange.paper import PaperExchange
from backend.portfolio import painel
from backend.strategies.conservador import Conservador
from backend.strategies.spqvj import Spqvj

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


class Cliente:
    """Binance de mentira: conta as chamadas e pode falhar."""
    def __init__(self, preco="5.50", falha=False):
        self.preco, self.falha, self.chamadas = preco, falha, 0
    def get(self, url, params=None, timeout=None):
        self.chamadas += 1
        if self.falha:
            raise httpx.ConnectError("sem rede")
        return httpx.Response(200, json={"symbol": "USDTBRL", "price": self.preco}, request=httpx.Request("GET", url))


def con_com_robo(classe=Conservador):
    con = database.conectar(":memory:"); database.iniciar(con)
    ex = PaperExchange({"BTC": D("0.3"), "USDT": D("20000")}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    g = classe(ex, "BTCUSDT", D("0.3"), D("20000"), con=con)
    g.iniciar(D("50000")); g.tick(D("52500")); g.tick(D("50000")); g.salvar()
    return con, ex, g


def test_sem_robo_devolve_painel_vazio_sem_quebrar():
    con = database.conectar(":memory:"); database.iniciar(con)
    p = painel.montar(con, painel.Cotacao(Cliente()))
    assert p["moedas"] == [] and p["operacao"] is None and p["robo"]["ativo"] is False


def test_moeda_em_destaque_e_usdt_brl_so_como_referencia():
    con, ex, g = con_com_robo()
    p = painel.montar(con, painel.Cotacao(Cliente("5.50")))
    btc = next(m for m in p["moedas"] if m["moeda"] == "BTC")
    assert p["moeda_principal"] == "BTC" and D(btc["total"]) == ex.saldo("BTC") + ex.saldo_preso("BTC")
    assert btc["referencia"]["rotulo"] == "referência" and p["total_referencia"]["rotulo"] == "referência"
    assert D(btc["referencia"]["brl"]) == D(btc["referencia"]["usdt"]) * D("5.50")
    usdt = next(m for m in p["moedas"] if m["moeda"] == "USDT")
    assert D(p["total_referencia"]["usdt"]) == D(btc["referencia"]["usdt"]) + D(usdt["referencia"]["usdt"])


def test_ganho_em_moeda_taxas_e_ciclos_vem_do_robo():
    con, ex, g = con_com_robo()
    op = painel.montar(con, painel.Cotacao(Cliente()))["operacao"]
    assert op["ganho_em_moeda"]["moeda"] == "BTC" and D(op["ganho_em_moeda"]["total"]) == g.lucro_total_em_moeda(D("50000"))
    assert op["ciclos"]["total"] == g.ciclos_total() >= 1 and D(op["moeda_inicial"]) == D("0.3")
    assert op["taxas"]["por_moeda"] and D(op["taxas"]["equivalente"]["usdt"]) > 0 and op["estrategia"] == "conservador"


def test_funciona_com_spqvj_e_com_estado_pausado():
    con, ex, g = con_com_robo(Spqvj)
    g.pausar(); g.salvar()
    op = painel.montar(con, painel.Cotacao(Cliente()))["operacao"]
    assert op["estrategia"] == "spqvj" and op["pausado"] is True


def test_cotacao_brl_com_cache_e_falha_nao_derruba_o_painel():
    cli = Cliente()
    c = painel.Cotacao(cli, ttl_s=60)
    assert c.usdt_brl() == (D("5.50"), False) and c.usdt_brl()[0] == D("5.50") and cli.chamadas == 1   # cache
    c.em -= 120; cli.falha = True                       # venceu e a rede caiu: usa o último valor, marcado como velho
    assert c.usdt_brl() == (D("5.50"), True)
    con, ex, g = con_com_robo()
    p = painel.montar(con, painel.Cotacao(Cliente(falha=True)))
    assert p["total_referencia"]["brl"] is None and D(p["total_referencia"]["usdt"]) > 0   # sem BRL, mas o painel vem


def test_indicador_robo_ativo_ou_inativo_pelo_heartbeat():
    con, ex, g = con_com_robo()
    agora = 1_800_000_000_000
    con.execute("INSERT OR REPLACE INTO settings VALUES ('heartbeat', ?)", (str(agora - 30_000),)); con.commit()
    assert painel.montar(con, painel.Cotacao(Cliente()), agora)["robo"]["ativo"] is True
    assert painel.montar(con, painel.Cotacao(Cliente()), agora + 120_000)["robo"]["ativo"] is False


def test_rota_carteira_serializa_e_painel_nao_escreve_no_banco(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import config
    from backend.api import main
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "c.db"))
    monkeypatch.setattr(main, "_cotacao", painel.Cotacao(Cliente("5.00")))
    con = database.conectar(str(tmp_path / "c.db")); database.iniciar(con)
    ex = PaperExchange({"BTC": D("0.3"), "USDT": D("20000")}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    g = Conservador(ex, "BTCUSDT", D("0.3"), D("20000"), con=con); g.iniciar(D("50000")); g.salvar()
    antes = con.execute("SELECT valor FROM settings WHERE chave='paper_state'").fetchone()[0]
    r = TestClient(main.app).get("/carteira")
    j = r.json()
    assert isinstance(j["moedas"][0]["total"], str) and isinstance(j["preco"], str) and isinstance(j["operacao"]["moeda_inicial"], str)
    assert r.status_code == 200 and r.json()["moeda_principal"] == "BTC" and r.json()["operacao"]["estado"] == "OPERANDO"
    assert con.execute("SELECT valor FROM settings WHERE chave='paper_state'").fetchone()[0] == antes


def test_variacao_da_moeda_e_diferente_do_ganho():
    con, ex, g = con_com_robo()
    op = painel.montar(con, painel.Cotacao(Cliente()))["operacao"]
    assert D(op["variacao_moeda"]["valor"]) == g.base_robo - g.base_total0
    assert op["variacao_moeda"]["valor"] != op["ganho_em_moeda"]["total"]      # duas medidas, dois campos


def test_pior_queda_guarda_pico_e_maior_recuo():
    con = database.conectar(":memory:"); database.iniciar(con)
    for p in ("1.00", "1.10", "0.99", "1.05", "1.20", "1.14"):
        painel.atualizar_pior_queda(con, D(p))
    pico, pior = json.loads(con.execute("SELECT valor FROM settings WHERE chave='queda'").fetchone()[0])
    assert D(pico) == D("1.20") and D(pior) == D("0.11") / D("1.10")           # 1.10 -> 0.99 foi a maior queda (10%)
    con2, ex, g = con_com_robo()
    painel.atualizar_pior_queda(con2, D("0.5")); painel.atualizar_pior_queda(con2, D("0.45"))
    assert D(painel.montar(con2, painel.Cotacao(Cliente()))["operacao"]["pior_queda_pct"]) == D("10")


def test_numeros_nunca_saem_em_notacao_cientifica():
    assert painel._texto({"a": D("0E-28"), "b": [D("1E+3")]}) == {"a": "0.0000000000000000000000000000", "b": ["1000"]}
