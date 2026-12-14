"""Experimento de 4 grades com tamanho fixo (compra 1000 USDT, venda 0,025 BTC)."""
import random
from decimal import Decimal as D

from backend.db import database
from backend.exchange.base import RegrasPar
from backend.exchange.paper import PaperExchange
from backend.strategies import grid_base as gb
from backend.strategies.conservador import Conservador

REGRAS = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def novo(espaco="0.005", con=None, stops=False):
    ex = PaperExchange({"BTC": D("0.5"), "USDT": D("20000")}, [REGRAS], {"BTCUSDT": D("50000")}, D("0.001"))
    kw = {} if stops else dict(sl=D(1), sg=D(10 ** 9))
    g = Conservador(ex, "BTCUSDT", D("0.075"), D("20000"), D(espaco), con=con, compra_fixa_usdt=D("1000"), **kw)
    g.iniciar(D("50000"))
    return ex, g


def test_ordens_iniciais_tem_tamanho_fixo():
    ex, g = novo()
    abertas = ex.ordens_abertas()
    vendas = [o for o in abertas if o.lado == "SELL"]; compras = [o for o in abertas if o.lado == "BUY"]
    assert len(vendas) == len(compras) == 3
    assert all(o.quantidade == D("0.025") for o in vendas)
    assert all(D("999") < o.preco * o.quantidade <= D("1000") for o in compras)


def test_ordens_de_reposicao_tambem_sao_fixas():
    ex, g = novo()
    g.tick(D("50250")); g.tick(D("50000"))            # vende no degrau +1 e recompra no 0 (ciclo)
    for o in ex.ordens_abertas():
        assert o.quantidade == D("0.025") if o.lado == "SELL" else D("990") < o.preco * o.quantidade <= D("1000")
    assert g.ciclos_total() >= 1 and g.invariante_ok()


def test_caminho_aleatorio_mantem_a_grade_integra_e_sem_parar_nos_stops():
    for esp in ("0.005", "0.01", "0.02", "0.05"):
        random.seed(7)
        ex, g = novo(esp)
        p = D("50000")
        for _ in range(600):
            p = (p * (1 + D(random.uniform(-0.004, 0.004)))).quantize(D("0.01"))
            g.tick(p)
            assert g.invariante_ok() and g.estado == gb.OPERANDO
        assert ex.saldo("USDT") >= 0 and ex.saldo("BTC") >= 0


def test_salvar_e_restaurar_guarda_o_tamanho_fixo():
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo(con=con)
    g.tick(D("50250")); g.salvar()
    g2 = Conservador.restaurar(ex, con, "BTCUSDT")
    assert g2.compra_fixa_usdt == D("1000") and g2.sl == D(1)


def test_com_stops_o_sl_ainda_vale():
    ex, g = novo("0.005", stops=True)
    g.tick(D("48000")); assert g.estado == gb.PAUSADO_SL


def test_relatorio_compara_e_ordena(tmp_path, capsys):
    import importlib.util, os
    caminho = os.path.join(os.path.dirname(__file__), "..", "scripts", "relatorio_multigrade.py")
    spec = importlib.util.spec_from_file_location("rel", caminho); rel = importlib.util.module_from_spec(spec); spec.loader.exec_module(rel)
    for esp, nome in (("0.005", "0_5"), ("0.05", "5")):
        con = database.conectar(str(tmp_path / f"multi_{nome}.db")); database.iniciar(con)
        ex, g = novo(esp, con=con)
        for p in ("50300", "50000", "49700", "50000"):
            g.tick(D(p))
        g.salvar(); con.close()
    rel.main(str(tmp_path))
    out = capsys.readouterr().out
    assert "0.5%" in out.replace("  ", " ") or "0.5%" in out
    assert "Melhor: grade de" in out and "Ganho USDT" in out


def test_inicio_novo_nao_repassa_o_historico_anterior():
    """Bug real: a 1ª conexão repassava ~1000 velas de ANTES do início pela grade (ciclos de mentira)."""
    from backend.engine.retomar import marcar_inicio, repor_perdidas
    from backend.market.candles import Vela
    con = database.conectar(":memory:"); database.iniciar(con)
    ex, g = novo("0.005", con=con)
    inicio = 1_700_000_000_000
    marcar_inicio(g, inicio)
    velho = [Vela("BTCUSDT", "1m", inicio - 60000 * i, D(50000), D(51000), D(49000), D(50000), D(1), True) for i in range(1, 50)]
    assert repor_perdidas(g, velho) == 0 and g.ciclos_total() == 0 and len(ex.execucoes) == 0
    novo_v = Vela("BTCUSDT", "1m", inicio + 60000, D(50000), D(50300), D(49700), D(50000), D(1), True)
    assert repor_perdidas(g, [novo_v]) == 1 and g.ciclos_total() >= 1      # o que vem depois do início conta
