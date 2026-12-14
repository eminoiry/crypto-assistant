import asyncio
import json
from decimal import Decimal as D

import pytest
from backend.db import database
from backend.market import candles, indicators as ind
from backend.market.candles import Vela
from backend.market.feed import Feed, url_stream


def v(i, o, h, l, c, fechada=True):
    return Vela("BTCUSDT", "1h", i * 3600000, D(o), D(h), D(l), D(c), D(1), fechada)


def test_parser_rest_e_websocket():
    linha = [1796842800000, "50919.22", "50919.22", "49123.00", "49916.86", "4439.89", 0]
    assert candles.de_rest("BTCUSDT", "1h", linha).fechamento == D("49916.86")
    msg = {"stream": "btcusdt@kline_1m", "data": {"e": "kline", "k": {
        "s": "BTCUSDT", "i": "1m", "t": 5, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "9", "x": False}}}
    vela = candles.de_websocket(msg)
    assert vela.intervalo == "1m" and not vela.fechada and vela.maxima == D(2)
    futura = [1, "1", "1", "1", "1", "1", 5000]
    assert candles.de_rest("X", "1h", futura, agora_ms=4000).fechada is False  # ainda em andamento
    assert candles.de_rest("X", "1h", futura, agora_ms=6000).fechada is True
    assert candles.de_websocket({"data": {"e": "outra"}}) is None


def test_banco_atualiza_vela_aberta_e_le_em_ordem():
    con = database.conectar(":memory:"); database.iniciar(con)
    candles.salvar(con, [v(1, 10, 11, 9, 10), v(2, 10, 12, 10, 11, fechada=False)])
    candles.salvar(con, [v(2, 10, 13, 10, "12.5")])  # mesma vela, regravada
    lidas = candles.ler(con, "BTCUSDT", "1h")
    assert [x.abertura_ms for x in lidas] == [3600000, 7200000]
    assert lidas[1].maxima == D(13) and lidas[1].fechada


def test_media_movel_e_rsi():
    fech = [D(x) for x in range(1, 20)]
    assert ind.media_movel(fech, 5) == D(17)
    assert ind.rsi(fech) == D(100)                      # só sobe
    assert ind.rsi(list(reversed(fech))) == D(0)        # só desce
    assert ind.rsi([D(1)] * 20) == D(50)                # parado
    assert ind.rsi(fech[:5]) is None                    # poucos dados
    # exemplo clássico de Wilder (14 períodos) ~ 70.5
    cl = [D(x) for x in "44.34 44.09 44.15 43.61 44.33 44.83 45.10 45.42 45.84 46.08 45.89 46.03 45.61 46.28 46.28".split()]
    assert abs(ind.rsi(cl) - D("70.53")) < D("0.1")


def test_atr_e_volatilidade():
    velas = [v(i, 10, 12, 8, 10) for i in range(16)]    # amplitude constante 4
    assert ind.atr(velas) == D(4)
    assert ind.volatilidade([D(10)] * 25) == 0
    assert ind.volatilidade([D(1), D(2)]) is None


def test_suporte_resistencia():
    # vale em 5 (fundo) e pico em 15 (topo), preço atual 10
    precos = [10, 9, 8, 7, 6, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 14, 13, 12, 11, 10]
    velas = [v(i, p, p + 0.5, p - 0.5, p) for i, p in enumerate(precos)]
    sup, res = ind.suporte_resistencia(velas, D(10))
    assert sup == D("4.5") and res == D("15.5")


class WsFalso:
    def __init__(self, msgs, falha=False): self.msgs, self.falha = msgs, falha
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    def __aiter__(self): return self._it()
    async def _it(self):
        for m in self.msgs: yield m
        if self.falha: raise ConnectionError("caiu")


def test_feed_reconecta_e_entrega_velas():
    msg = json.dumps({"data": {"e": "kline", "k": {"s": "BTCUSDT", "i": "1m", "t": 1, "o": "1",
                      "h": "1", "l": "1", "c": "1", "v": "1", "x": True}}})
    tentativas = []
    def conectar(url):
        tentativas.append(url)
        return WsFalso([msg], falha=len(tentativas) == 1)
    recebidas = []
    conexoes = []
    feed = Feed(["BTCUSDT"], ["1m"], recebidas.append, conectar, ao_conectar=lambda: conexoes.append(1))
    assert not feed.atualizado()
    async def teste():
        t = asyncio.create_task(feed.rodar(espera_max_s=0.01))
        await asyncio.sleep(1.5)  # 1ª espera de 1s, depois reconecta
        t.cancel()
    asyncio.run(teste())
    assert len(tentativas) >= 2 and len(recebidas) >= 2 and feed.reconexoes >= 1
    assert feed.atualizado() and len(conexoes) == len(tentativas)  # backfill a cada conexão


def test_url_stream():
    assert url_stream(["BTCUSDT", "ETHUSDT"], ["1m"]).endswith("btcusdt@kline_1m/ethusdt@kline_1m")


def test_sincronizar_e_gravador_gravam_no_banco(tmp_path):
    from backend.market.feed import sincronizar, Gravador
    caminho = str(tmp_path / "t.db")
    con = database.conectar(caminho); database.iniciar(con)
    sincronizar(caminho, ["BTCUSDT"], ["1h", "1d"], 10,
                baixar=lambda s, i, n: [Vela(s, i, 1, D(1), D(1), D(1), D(1), D(1))])
    assert len(candles.ler(con, "BTCUSDT", "1h")) == 1 and len(candles.ler(con, "BTCUSDT", "1d")) == 1
    Gravador(caminho)(Vela("ETHUSDT", "1m", 9, D(2), D(2), D(2), D(2), D(2), False))
    assert candles.ler(con, "ETHUSDT", "1m")[0].fechada is False


def test_erro_no_callback_nao_derruba_conexao():
    msg = json.dumps({"data": {"e": "kline", "k": {"s": "BTCUSDT", "i": "1m", "t": 1, "o": "1",
                      "h": "1", "l": "1", "c": "1", "v": "1", "x": True}}})
    chamadas = []
    def quebrado(vela):
        chamadas.append(1); raise ValueError("bug nosso")
    feed = Feed(["BTCUSDT"], ["1m"], quebrado, lambda url: WsFalso([msg, msg]))
    async def teste():
        t = asyncio.create_task(feed.rodar()); await asyncio.sleep(0.3); t.cancel()
    asyncio.run(teste())
    assert isinstance(feed.ultimo_erro_callback, ValueError) and feed.ultimo_erro is None and len(chamadas) >= 2
