from decimal import Decimal as D
import pytest
from backend.exchange.base import RegrasPar, ErroOrdem
from backend.exchange.paper import PaperExchange

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def nova(btc="1", usdt="10000"):
    return PaperExchange({"BTC": D(btc), "USDT": D(usdt)}, [REGRAS], {"BTCUSDT": D("50000")})


def test_compra_cobra_taxa_em_btc():
    ex = nova()
    ex.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    assert ex.saldo("USDT") == D("9510") and ex.saldo_preso("USDT") == D("490")
    f = ex.definir_preco("BTCUSDT", D("48900"))
    assert f[0].moeda_taxa == "BTC" and f[0].taxa == D("0.00001")
    assert ex.saldo("BTC") == D("1.00999") and ex.saldo_preso("USDT") == 0


def test_venda_cobra_taxa_em_usdt():
    ex = nova()
    ex.criar_ordem("BTCUSDT", "SELL", D("51000"), D("0.01"))
    assert ex.saldo("BTC") == D("0.99")
    f = ex.definir_preco("BTCUSDT", D("51000"))
    assert f[0].moeda_taxa == "USDT" and f[0].taxa == D("0.51")
    assert ex.saldo("USDT") == D("10000") + D("510") - D("0.51")


def test_ordem_nao_executa_sem_cruzar():
    ex = nova()
    ex.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    assert ex.definir_preco("BTCUSDT", D("49500")) == []
    assert len(ex.ordens_abertas()) == 1


def test_cancelar_devolve_saldo():
    ex = nova()
    o = ex.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    ex.cancelar_ordem(o.id)
    assert ex.saldo("USDT") == D("10000") and ex.ordens_abertas() == []
    with pytest.raises(ErroOrdem):
        ex.cancelar_ordem(o.id)


@pytest.mark.parametrize("preco,qtd", [
    ("49000.005", "0.01"),   # fora do passo de preço
    ("49000", "0.000001"),   # abaixo do mínimo
    ("49000", "0.000015"),   # fora do passo de quantidade? (0.000015 não é múltiplo de 0.00001)
    ("1", "0.00001"),        # valor total abaixo do mínimo
    ("49000", "5"),          # saldo insuficiente
])
def test_ordens_invalidas(preco, qtd):
    with pytest.raises(ErroOrdem):
        nova().criar_ordem("BTCUSDT", "BUY", D(preco), D(qtd))


def test_parciais_somam_uma_execucao_total():
    a, b = nova(), nova()
    a.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    a.definir_preco("BTCUSDT", D("48000"))
    o = b.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    b.executar_parcial(o.id, D("0.004"))
    assert b.ordem(o.id).status == "PARCIAL"
    b.executar_parcial(o.id, D("0.006"))
    assert b.ordem(o.id).status == "EXECUTADA"
    assert (b.saldo("BTC"), b.saldo("USDT"), b.saldo_preso("USDT")) == \
           (a.saldo("BTC"), a.saldo("USDT"), a.saldo_preso("USDT"))


def test_cancelar_apos_parcial_devolve_so_o_restante():
    ex = nova()
    o = ex.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    ex.executar_parcial(o.id, D("0.004"))
    ex.cancelar_ordem(o.id)
    assert ex.saldo_preso("USDT") == 0
    assert ex.saldo("USDT") == D("10000") - D("196")  # só os 0.004 BTC comprados foram pagos
    assert ex.saldo("BTC") == D("1.003996")


@pytest.mark.parametrize("lado,preco", [("BUY", "50000"), ("BUY", "51000"), ("SELL", "49000")])
def test_ordem_que_cruza_mercado_e_recusada(lado, preco):
    with pytest.raises(ErroOrdem):
        nova().criar_ordem("BTCUSDT", lado, D(preco), D("0.01"))


def test_taxa_exposta():
    assert nova().taxa("BTCUSDT") == D("0.001")


def test_persistencia_sobrevive_reinicio():
    from backend.db import database
    con = database.conectar(":memory:"); database.iniciar(con)
    assert PaperExchange.carregar(con, [REGRAS]) is None
    ex = nova()
    o = ex.criar_ordem("BTCUSDT", "BUY", D("49000"), D("0.01"))
    ex.executar_parcial(o.id, D("0.004"))
    ex.salvar(con)
    nv = PaperExchange.carregar(con, [REGRAS])
    assert (nv.saldo("BTC"), nv.saldo("USDT"), nv.saldo_preso("USDT")) == \
           (ex.saldo("BTC"), ex.saldo("USDT"), ex.saldo_preso("USDT"))
    assert nv.ordem(o.id).status == "PARCIAL" and nv.ordem(o.id).executada == D("0.004")
    assert nv.criar_ordem("BTCUSDT", "BUY", D("48000"), D("0.01")).id != o.id  # ids não repetem
