"""Fase 11: corretora Binance Testnet contra uma Binance falsa. Sem rede."""
from decimal import Decimal as D

import httpx
import pytest

from backend.api import leitura
from backend.db import database
from backend.engine.robo import Robo
from backend.exchange import binance
from backend.exchange.base import RegrasPar
from backend.market import candles
from backend.market.candles import Vela
from backend.portfolio import painel

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


class Falsa:
    """Guarda ordens e negócios como a Binance; `falhar` faz o próximo pedido daquele método ficar sem resposta."""

    def __init__(self):
        self.ordens, self.trades, self.falhar, self.chamadas, self.n = {}, [], {}, [], 0

    def acertar_relogio(self):
        pass

    def __call__(self, metodo, caminho, assinado=True, **p):
        self.chamadas.append((metodo, caminho))
        falha = self.falhar.pop((metodo, caminho), None)
        if falha == "antes":
            raise binance.Incerto("sem resposta")
        r = self._responder(metodo, caminho, p)
        if falha == "depois":                 # a Binance fez, mas a resposta se perdeu
            raise binance.Incerto("sem resposta")
        return r

    def _responder(self, metodo, caminho, p):
        if caminho == "/api/v3/account/commission":
            return {"standardCommission": {"maker": "0.001", "taker": "0.001", "buyer": "0", "seller": "0"}}
        if caminho == "/api/v3/account":
            return {"balances": [{"asset": "BTC", "free": "1", "locked": "0"}, {"asset": "USDT", "free": "100000", "locked": "0"}]}
        if caminho == "/api/v3/ticker/price":
            return {"price": "50000"}
        if caminho == "/api/v3/openOrders":
            return [dict(o) for o in self.ordens.values() if o["status"] in ("NEW", "PARTIALLY_FILLED")]
        if caminho == "/api/v3/myTrades":
            return [t for t in self.trades if t["id"] >= p.get("fromId", 0) and p.get("orderId") in (None, t["orderId"])]
        if metodo == "POST":
            self.n += 1
            o = {"orderId": self.n, "clientOrderId": p["newClientOrderId"], "status": "NEW", "side": p["side"],
                 "price": p.get("price"), "origQty": p["quantity"], "executedQty": "0"}
            self.ordens[o["clientOrderId"]] = o
            if p["type"] == "MARKET":
                self.executar(o["clientOrderId"], preco="50000")
                t = self.trades[-1]
                return {**o, "transactTime": 1, "cummulativeQuoteQty": str(D(t["price"]) * D(t["qty"])),
                        "fills": [{"commission": t["commission"], "commissionAsset": t["commissionAsset"]}]}
            return o
        achou = self.ordens.get(p.get("origClientOrderId")) or next((o for o in self.ordens.values() if o["orderId"] == p.get("orderId")), None)
        if achou is None:
            raise binance.Recusa(-2013, "Order does not exist.")
        if metodo == "DELETE":
            if achou["status"] not in ("NEW", "PARTIALLY_FILLED"):
                raise binance.Recusa(-2011, "Unknown order sent.")
            achou["status"] = "CANCELED"
        return dict(achou)

    def executar(self, cid, qtd=None, preco=None, moeda_taxa=None):
        o = self.ordens[cid]
        qtd = D(qtd or o["origQty"])
        preco = preco or o["price"]
        o["executedQty"] = str(D(o["executedQty"]) + qtd)
        o["status"] = "FILLED" if D(o["executedQty"]) >= D(o["origQty"]) else "PARTIALLY_FILLED"
        bruto, moeda = (qtd, "BTC") if o["side"] == "BUY" else (qtd * D(preco), "USDT")
        self.trades.append({"id": len(self.trades) + 1, "orderId": o["orderId"], "price": preco, "qty": str(qtd),
                            "commission": str(bruto * D("0.001")), "commissionAsset": moeda_taxa or moeda, "time": 1})

    def abertas(self, lado):
        return sorted((c for c, o in self.ordens.items() if o["side"] == lado and o["status"] == "NEW"),
                      key=lambda c: D(self.ordens[c]["price"] or 0), reverse=lado == "BUY")


@pytest.fixture
def cenario(tmp_path):
    con = database.conectar(str(tmp_path / "t.db")); database.iniciar(con)
    con.execute("INSERT INTO settings VALUES ('modo','testnet')")
    candles.salvar(con, [Vela("BTCUSDT", "1m", 0, D(50000), D(50000), D(50000), D(50000), D(1))])
    api = Falsa()
    ex = binance.BinanceExchange(REGRAS, api)
    ex.conectar()
    robo = Robo(con, regras=REGRAS, modo="testnet")
    robo.corretora = ex
    assert robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}) == "ok"
    return con, api, ex, robo


def rodar(robo):
    robo.aplicar(robo.buscar())


def avisos(con, tipo):
    return [l[0] for l in con.execute("SELECT mensagem FROM events WHERE tipo=?", (tipo,))]


def test_execucao_cria_oposta_e_conta_uma_vez_so(cenario):
    con, api, ex, robo = cenario
    g = robo.grid
    assert len(ex.ordens_abertas()) == 6 and g.invariante_ok()
    venda = api.abertas("SELL")[0]
    api.executar(venda, qtd="0.04")                      # parcial: ainda sem oposta
    rodar(robo)
    assert ex.ordem(venda).status == "PARCIAL" and g.base_robo == D("0.26")
    api.executar(venda, qtd="0.06")
    ex.definir_preco("BTCUSDT", D(50600))
    rodar(robo)
    rodar(robo)                                          # repetir não conta de novo
    assert g.base_robo == D("0.2") and g.invariante_ok() and len(ex.ordens_abertas()) == 6
    # reinício: tudo volta do banco, sem contar a execução outra vez
    ex2 = binance.BinanceExchange.carregar(con, api)
    robo2 = Robo.carregar(con, modo="testnet")
    robo2.corretora, robo2.grid.ex = ex2, ex2
    rodar(robo2)
    assert robo2.grid.base_robo == D("0.2") and not robo2.grid.pausado
    assert leitura.estado(con, painel.montar(con, type("C", (), {"usdt_brl": lambda s: (None, False)})()))["config"]["modo"] == "testnet"


def test_pedido_sem_resposta_nao_repete_e_a_orfa_e_cancelada(cenario):
    con, api, ex, robo = cenario
    api.executar(api.abertas("SELL")[0])
    ex.definir_preco("BTCUSDT", D(50600))            # o preço subiu: a recompra já cabe abaixo dele
    api.falhar[("POST", "/api/v3/order")] = "depois"     # a oposta foi criada, mas não sabemos
    rodar(robo)
    orfas = [c for c, o in api.ordens.items() if o["status"] == "NEW" and c not in ex._ordens]
    assert len(orfas) == 1
    rodar(robo)
    assert api.ordens[orfas[0]]["status"] == "CANCELED" and not robo.grid.pausado
    rodar(robo)                                          # confirma o cancelamento e libera
    robo.grid.tick(D("50600"))                           # agora recria a pendente
    assert len(ex.ordens_abertas()) == 6 and robo.grid.invariante_ok()


def test_ordem_que_sumiu_pausa_e_avisa(cenario):
    con, api, ex, robo = cenario
    api.ordens[api.abertas("BUY")[0]]["status"] = "CANCELED"
    rodar(robo)
    assert robo.grid.pausado and "sumiu" in avisos(con, "corretora_divergente")[0]
    assert not ex.ordens_abertas()


def test_execucao_no_meio_do_cancelamento_entra_na_conta(cenario):
    con, api, ex, robo = cenario
    compra = api.abertas("BUY")[0]
    api.executar(compra, qtd="0.05")                     # o robô ainda não viu
    robo.grid._cancelar_todas()
    assert robo.grid.base_robo == D("0.3") + D("0.05") * D("0.999")


def test_pausar_com_parcial_cria_so_a_pendente(cenario):
    con, api, ex, robo = cenario
    api.executar(api.abertas("BUY")[0], qtd="0.05")
    robo.grid.pausar()
    assert sum(1 for n in robo.grid.niveis.values() if n.pend) >= 5 and not any(n.ordem for n in robo.grid.niveis.values())
    assert not ex.ordens_abertas() and robo.grid.base_robo > D("0.3")


def test_parar_tudo_sem_confirmacao_avisa_e_cancela_depois(cenario):
    con, api, ex, robo = cenario
    api.falhar[("DELETE", "/api/v3/order")] = "antes"
    assert robo.parar_tudo() == "ok"
    assert "não confirmou" in avisos(con, "parada_emergencia")[0]
    assert len(api.abertas("BUY") + api.abertas("SELL")) == 1
    rodar(robo)
    assert not api.abertas("BUY") + api.abertas("SELL")


def test_mercado_sem_resposta_nao_reenvia(cenario):
    con, api, ex, robo = cenario
    api.falhar[("POST", "/api/v3/order")] = "depois"
    antes = api.n
    with pytest.raises(binance.ErroOrdem):
        ex.ordem_a_mercado("BTCUSDT", "SELL", D("0.01"))
    rodar(robo)
    assert api.n == antes + 1 and robo.grid.pausado and "sem resposta" in avisos(con, "corretora_divergente")[0]


def test_taxa_em_bnb_nao_desconta_da_carteira(cenario):
    con, api, ex, robo = cenario
    api.executar(api.abertas("BUY")[0], moeda_taxa="BNB")
    rodar(robo)
    assert robo.grid.base_robo == D("0.4") and "BNB" in robo.grid.taxas


def test_erros_nunca_levam_chave_nem_endereco():
    def responder(pedido):
        if "account" in str(pedido.url):
            return httpx.Response(401, json={"code": -2015, "msg": "Invalid API-key."})
        raise httpx.ConnectError("falhou em " + str(pedido.url))
    api = binance.Api("CHAVE123", "SEGREDO456", httpx.Client(transport=httpx.MockTransport(responder)))
    for caminho in ("/api/v3/account", "/api/v3/openOrders"):
        with pytest.raises(binance.ErroOrdem) as e:
            api("GET", caminho)
        texto = str(e.value)
        assert not any(x in texto for x in ("CHAVE123", "SEGREDO456", "signature", "testnet.binance"))


def test_config_testnet_usa_banco_separado(monkeypatch):
    from backend import config
    monkeypatch.setenv("TRADING_MODE", "testnet")
    monkeypatch.setenv("DB_PATH", "data/assistente.db")
    assert config.carregar().db_path.endswith("data/assistente-testnet.db")
    monkeypatch.setenv("TRADING_MODE", "qualquer")
    assert config.carregar().trading_mode == "paper"


def test_mercado_sem_resposta_entra_na_conta_e_nao_vende_duas_vezes(cenario):
    con, api, ex, robo = cenario
    g = robo.grid
    g._stop_loss(D("47000"))
    api.falhar[("POST", "/api/v3/order")] = "depois"      # vendeu, mas a resposta se perdeu
    with pytest.raises(binance.ErroOrdem):
        g.decidir("vender", D("47000"), confirmado=True)
    posts = [c for c in api.chamadas if c[0] == "POST"]
    with pytest.raises(binance.ErroOrdem):
        g.decidir("vender", D("47000"), confirmado=True)
    assert [c for c in api.chamadas if c[0] == "POST"] == posts
    rodar(robo)
    rodar(robo)
    assert g.base_robo == 0 and not ex._incertas
    assert con.execute("SELECT COUNT(*) FROM fills").fetchone()[0] == 1


def test_cancelamento_que_falhou_na_pausa_e_refeito(cenario):
    con, api, ex, robo = cenario
    api.falhar[("DELETE", "/api/v3/order")] = "antes"
    robo.grid.pausar()
    assert "não confirmou" in avisos(con, "robo_pausado")[0]
    rodar(robo)
    assert not api.abertas("BUY") + api.abertas("SELL")
    assert sum(1 for n in robo.grid.niveis.values() if n.pend) == 6


def test_ordem_sumida_volta_ao_retomar(cenario):
    con, api, ex, robo = cenario
    api.ordens[api.abertas("BUY")[0]]["status"] = "CANCELED"
    rodar(robo)
    robo.grid.retomar_criacao()
    robo.grid.tick(D("50000"))
    assert len(ex.ordens_abertas()) == 6 and robo.grid.invariante_ok()


@pytest.mark.parametrize("status,codigo", [(400, -1007), (400, -1006), (408, 0), (503, 0)])
def test_resposta_desconhecida_nao_e_recusa(status, codigo):
    api = binance.Api("c", "s", httpx.Client(transport=httpx.MockTransport(lambda p: httpx.Response(status, json={"code": codigo}))))
    with pytest.raises(binance.Incerto):
        api("POST", "/api/v3/order")


def test_conta_sem_resposta_avisa_uma_vez(cenario):
    con, api, ex, robo = cenario
    ex._visto -= 100
    robo.vigiar_corretora()
    robo.vigiar_corretora()
    rodar(robo)
    robo.vigiar_corretora()
    assert len(avisos(con, "corretora_sem_resposta")) == 1 and len(avisos(con, "corretora_voltou")) == 1


def test_testnet_zerada_nao_deixa_o_robo_cego(cenario):
    con, api, ex, robo = cenario
    api.executar(api.abertas("SELL")[0])
    ex.definir_preco("BTCUSDT", D(50600))
    rodar(robo)
    assert ex._ultimo_trade == 1
    api.ordens, api.trades = {}, []                       # reinício mensal
    rodar(robo)
    assert ex._ultimo_trade == -1 and robo.grid.pausado


def test_spqvj_queda_brusca_antes_de_saber_das_execucoes(cenario):
    con, api, ex, robo = cenario
    robo.parar_tudo()
    assert robo.iniciar({"estrategia": "spqvj", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}) == "ok"
    g = robo.grid
    for cid in api.abertas("BUY"):                        # as duas compras executam na Binance
        api.executar(cid)
    g.tick(D("48000"))                                    # o preço chega antes da consulta
    rodar(robo)
    g.tick(D("48000"))
    assert g.estrategia == "conservador" and g.estado == "OPERANDO" and not g.pausado
    assert con.execute("SELECT COUNT(*) FROM fills").fetchone()[0] == 2
    assert len(ex.ordens_abertas()) <= 6 and g.invariante_ok()


def test_sugestao_cabe_no_usdt_livre(cenario):
    con = cenario[0]                                      # preço salvo: 50000
    assert leitura.sugestao_qtd(con, D(1), D(10000)) == D("0.196")
    assert leitura.sugestao_qtd(con, D("0.5"), D(100000)) == D("0.3")


def _lados(g):
    r = {"BUY": [], "SELL": []}
    for k, n in g.niveis.items():
        if n.ordem or n.pend:
            r[n.lado or n.pend["lado"]].append(int(k))
    return sorted(r["BUY"]), sorted(r["SELL"])


@pytest.mark.parametrize("compras,vendas", [(1, 1), (2, 1), (1, 2), (3, 3)])
def test_compra_e_venda_no_mesmo_giro_nao_recompra_onde_vendeu(cenario, compras, vendas):
    con, api, ex, robo = cenario
    g = robo.grid
    executadas = api.abertas("BUY")[:compras] + api.abertas("SELL")[:vendas]
    for cid in executadas:
        api.executar(cid)
    rodar(robo)
    g.tick(D(50000))
    b, v = _lados(g)
    assert len(b) + len(v) == 6 and max(b) < min(v) and g.invariante_ok()
    # os degraus casados voltam ao mesmo lugar: comprou em -1 e vendeu em +1, recoloca compra em -1 e venda em +1
    assert -compras in b and vendas in v
    # e nada do que executa a seguir sai no prejuízo: toda compra fica abaixo de toda venda já feita
    assert all(g._preco(k, "BUY") < g._preco(1, "SELL") for k in b)


def test_par_casado_rende_mais_moeda(cenario):
    con, api, ex, robo = cenario
    g = robo.grid
    compra, venda = api.abertas("BUY")[0], api.abertas("SELL")[0]
    api.executar(compra), api.executar(venda)
    rodar(robo)
    nova_compra = D(str(g.ex.ordem(g.niveis[-1].ordem).quantidade)) if g.niveis[-1].ordem else D(g.niveis[-1].pend["qtd"])
    assert nova_compra * D("0.999") > D("0.1")           # recompra mais BTC do que vendeu, já com a taxa


def test_spqvj_depois_da_troca_tambem_casa_compra_e_venda(cenario):
    con, api, ex, robo = cenario
    robo.parar_tudo()
    assert robo.iniciar({"estrategia": "spqvj", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}) == "ok"
    g = robo.grid
    g.tick(D("48900"))                                    # toca o -2: vira Conservador
    rodar(robo)
    g.tick(D("48900"))
    assert g.estrategia == "conservador"
    api.executar(api.abertas("BUY")[0]), api.executar(api.abertas("SELL")[0])
    rodar(robo)
    g.tick(D("48900"))
    b, v = _lados(g)
    assert max(b) < min(v) and g.invariante_ok()


def test_historico_nao_deixa_ordem_executada_como_aberta(cenario):
    con, api, ex, robo = cenario
    g = robo.grid
    api.executar(api.abertas("SELL")[0])
    g._stop_gain(D("52100"))                              # executou durante o cancelamento
    assert con.execute("SELECT COUNT(*) FROM orders WHERE status IN ('ABERTA','PARCIAL','FILLED')").fetchone()[0] == 0
