"""Fase 10: correlação BTC x ETH. Sem rede."""
import json
from decimal import Decimal as D

import httpx
import pytest

from backend.analysis import cenario, correlacao
from backend.market.candles import Vela
from backend.news import coleta


def velas(precos, simbolo="BTCUSDT", fechada=True):
    return [Vela(simbolo, "4h", i, D(str(p)), D(str(p)), D(str(p)), D(str(p)), D(1), fechada) for i, p in enumerate(precos)]


def onda(n=600):
    return [100 + (i % 7) for i in range(n)]


def com_eth_final(fator):
    """ETH = BTC * 0,05 o tempo todo, menos o último fechamento, multiplicado por `fator`."""
    b = onda()
    e = [p * 0.05 for p in b]
    e[-1] *= fator
    return correlacao.calcular(velas(b), velas(e, "ETHUSDT"))


def test_razao_parada_andam_juntos_sem_troca():
    c = com_eth_final(1)
    assert c["janelas"] == {"7d": 1.0, "30d": 1.0, "90d": 1.0}
    assert c["razao"] == 0.05 and c["barata"] is None and c["troca"] is None


def test_eth_barato_e_caro_com_taxa():
    c = com_eth_final(0.9)      # razão 0,045 contra média ~0,05: 0,05/0,045 = 1,111 -> menos 4 taxas = 10,6% (a média inclui o último preço)
    assert c["barata"] == "ETH" and c["troca"] == {"de": "BTC", "para": "ETH", "ganho_pct": 10.6}
    assert c["desvio_pct"] == -10.0
    c = com_eth_final(1.1)
    assert c["barata"] == "BTC" and c["troca"]["de"] == "ETH" and c["troca"]["ganho_pct"] == 9.5


def test_vela_faltando_ou_aberta_nao_desalinha():
    b = onda()
    e = velas([p * 0.05 for p in b], "ETHUSDT")
    del e[300]                                                   # buraco no ETH
    aberta = Vela("ETHUSDT", "4h", 600, D(1), D(1), D(1), D(1), D(1), False)
    c = correlacao.calcular(velas(b) + velas([1] * 601)[600:], e + [aberta])
    assert c["janelas"]["90d"] == 1.0 and c["razao"] == 0.05


def test_historico_curto():
    with pytest.raises(ValueError):
        correlacao.calcular(velas(onda(100)), velas(onda(100), "ETHUSDT"))


def test_eth_falha_e_o_relatorio_sai_mesmo_assim(monkeypatch):
    monkeypatch.setattr(coleta, "coletar", lambda *a, **k: (None, []))
    monkeypatch.setattr(coleta, "coletar_macro", lambda *a, **k: [])

    def baixar(simbolo, *_):
        if simbolo == "ETHUSDT":
            raise httpx.ConnectError("caiu")
        return velas(range(40000, 40600))

    rel = cenario.montar("nenhum", None, 0, baixar=baixar)
    assert rel["correlacao"] is None and json.dumps(rel)
    rel = cenario.montar("nenhum", None, 0, baixar=lambda s, *_: velas(range(40000, 40600), s))
    assert rel["correlacao"]["janelas"]["90d"] == 1.0 and json.dumps(rel)


def test_regra_para_subir_o_stop_gain():
    bom = {"janelas": {"30d": 0.7}, "eth_7d_pct": 1.0, "barata": "BTC"}
    assert correlacao.confirma_alta(bom)
    for ruim in (None, {**bom, "barata": "ETH"}, {**bom, "eth_7d_pct": -1.0}, {**bom, "janelas": {"30d": 0.5}},
                 {**bom, "janelas": {"30d": None}}):
        assert not correlacao.confirma_alta(ruim)
