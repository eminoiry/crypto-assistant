from decimal import Decimal as D

from backend.api import grafico
from backend.market.candles import Vela


def vela(i, f, mx=None, mn=None):
    return Vela("BTCUSDT", "15m", i * 900_000, D(f), D(mx or f), D(mn or f), D(f), D(1))


def test_bollinger_so_depois_de_20_velas_e_bandas_simetricas():
    fech = [D(100 + i) for i in range(25)]
    b = grafico.bollinger(fech)
    assert b[:19] == [None] * 19 and b[19]["meio"] == D("109.5")
    assert b[24]["alta"] - b[24]["meio"] == b[24]["meio"] - b[24]["baixa"] > 0


def test_bollinger_preco_parado_tem_banda_zero():
    b = grafico.bollinger([D(50)] * 20)[-1]
    assert b["alta"] == b["meio"] == b["baixa"] == D(50)


def test_suportes_e_resistencias_do_lado_certo_do_preco():
    v = [vela(0, 100)]
    for i, (f, mx, mn) in enumerate([(100, 101, 99), (101, 105, 100), (102, 110, 101), (103, 106, 102), (102, 104, 101),
                                     (100, 101, 90), (99, 100, 91), (101, 102, 95), (102, 103, 100), (101, 103, 100), (101, 102, 100)], 1):
        v.append(vela(i, f, mx, mn))
    r = grafico.suportes_resistencias(v)
    assert r["resistencias"] and all(p > v[-1].fechamento for p in r["resistencias"])
    assert r["suportes"] and all(p < v[-1].fechamento for p in r["suportes"])


def test_montar_usa_cache_e_devolve_decimais(monkeypatch):
    chamadas = []
    def falso(s, i, n):
        chamadas.append(1)
        return [vela(k, 100 + k) for k in range(100)]
    grafico._cache.clear()
    a = grafico.montar("BTCUSDT", "15m", 30, baixar_fn=falso)
    grafico.montar("BTCUSDT", "15m", 30, baixar_fn=falso)
    assert len(chamadas) == 1 and len(a["velas"]) == 30 and isinstance(a["velas"][0]["f"], D)
