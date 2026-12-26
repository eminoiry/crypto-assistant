"""Fase 9: notícias, cenários, resumo diário e gatilho do Stop-Gain. Sem rede."""
import asyncio
import datetime as dt
import json
from decimal import Decimal as D

import httpx
import pytest

from backend.analysis import cenario, ia
from backend.db import database
from backend.engine.robo import Robo
from backend.market import candles
from backend.market.candles import Vela
from backend.news import coleta

AGORA = int(dt.datetime(2026, 12, 21, 15, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)   # 12h em Brasília
RSS = b"""<rss><channel>
<item><title>Bitcoin sobe</title><link>https://exemplo.com/a</link><pubDate>2026-12-21 14:00:00</pubDate></item>
<item><title>Golpe</title><link>javascript:alert(1)</link><pubDate>2026-12-21 14:00:00</pubDate></item>
<item><title>Velha</title><link>https://exemplo.com/v</link><pubDate>Mon, 01 Dec 2026 10:00:00 +0000</pubDate></item>
</channel></rss>"""
BOA = {"resumo": ["a", "b", "c"], "vies": "alta", "estrategia": "spqvj", "porque_estrategia": "p",
       "cenarios": [{"se": "x", "entao": "y"}, {"se": "z", "entao": "w"}]}


class Resp:
    def __init__(self, content=b"", status=200, corpo=None):
        self.content, self.status_code, self._corpo = content, status, corpo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError

    def json(self):
        return self._corpo


class Cliente:
    def __init__(self, *respostas):
        self.respostas, self.urls = list(respostas), []

    def get(self, url, **k):
        self.urls.append(url)
        return self.respostas.pop(0)

    def post(self, url, **k):
        return self.get(url)


@pytest.fixture(autouse=True)
def _sem_rede_no_calendario(monkeypatch):
    from backend.news import calendario
    monkeypatch.setattr(calendario, "baixar", lambda *a, **k: [])

def velas(*_):
    return [Vela("BTCUSDT", "4h", i, D(40000 + i * 10), D(40010 + i * 10), D(39990 + i * 10), D(40000 + i * 10), D(1))
            for i in range(200)]


def test_rss_so_recente_e_http():
    assert [i["titulo"] for i in coleta.ler_rss(RSS, AGORA)] == ["Bitcoin sobe"]
    with pytest.raises(ValueError):
        coleta.ler_rss(b"<!DOCTYPE x><rss/>", AGORA)


def test_reserva_e_indisponivel():
    fonte, _ = coleta.coletar(AGORA, Cliente(Resp(status=403), Resp(RSS)))
    assert fonte == "Cointelegraph Brasil"
    assert coleta.coletar(AGORA, Cliente(Resp(status=500), Resp(b"nada"))) == (None, [])


def test_ia_invalida_cai_nas_regras():
    def falha(*_):
        raise ia.FalhaIA("fora do ar")
    rel = cenario.montar("gemini", None, AGORA, velas, Cliente(Resp(RSS)), falha)
    assert rel["autor"] == "regras" and rel["aviso_ia"] == "fora do ar" and rel["vies"] == "alta"
    assert len(rel["resumo"]) == 3 and len(rel["cenarios"]) == 2
    for ruim in ({}, {**BOA, "vies": "lua"}, {**BOA, "cenarios": BOA["cenarios"][:1]}, {**BOA, "resumo": [1]}):
        with pytest.raises(ia.FalhaIA):
            ia.validar(ruim)


def test_gemini_le_o_texto_e_nao_vaza_chave():
    corpo = {"steps": [{"type": "thought"}, {"content": [{"text": json.dumps(BOA)}]}]}
    assert ia.gemini("p", "chave", "m", Cliente(Resp(corpo=corpo)))["vies"] == "alta"
    with pytest.raises(ia.FalhaIA) as e:
        ia.gemini("p", "segredo123", "m", Cliente(Resp(status=429)))
    assert "segredo123" not in str(e.value)
    with pytest.raises(ia.FalhaIA):
        ia.gemini("p", "", "m")


@pytest.fixture
def con(tmp_path):
    c = database.conectar(str(tmp_path / "c.db"))
    database.iniciar(c)
    return c


def relatorio(autor="gemini", quando=AGORA):
    junto = {"janelas": {"30d": 0.9}, "eth_7d_pct": 2.0, "barata": None}      # Ethereum confirmando a alta
    return {**BOA, "gerado_ms": quando, "autor": autor, "provedor_pedido": autor, "correlacao": junto}


def test_resumo_diario_uma_vez_e_respeita_o_botao(con):
    madrugada = AGORA - 7 * 3600 * 1000                        # 5h em Brasília
    cenario.salvar(con, relatorio(quando=madrugada))
    assert not cenario.resumo_diario(con, madrugada)
    cenario.salvar(con, relatorio())
    assert cenario.resumo_diario(con, AGORA) and not cenario.resumo_diario(con, AGORA)
    cenario.gravar_ajuste(con, "cenario_telegram", "0")
    cenario.gravar_ajuste(con, "cenario_enviado_dia", "")
    cenario.resumo_diario(con, AGORA)
    assert [r[0] for r in con.execute("SELECT telegram_estado FROM events ORDER BY id")] == ["pendente", "ignorada"]


def test_prazo_e_troca_de_ia(con):
    assert cenario.precisa_gerar(con, "nenhum", AGORA)
    cenario.salvar(con, relatorio("nenhum"))
    assert not cenario.precisa_gerar(con, "nenhum", AGORA + 3600_000)
    assert cenario.precisa_gerar(con, "gemini", AGORA)
    assert cenario.precisa_gerar(con, "nenhum", AGORA + cenario.INTERVALO_MS)


def test_gatilho_do_stop_gain(con):
    candles.salvar(con, [Vela("BTCUSDT", "1m", AGORA, D(50000), D(50000), D(50000), D(50000), D(1), True)])
    robo = Robo(con)
    assert robo.iniciar({"estrategia": "agressivo", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "15000"}) == "ok"
    agora = cenario._agora()
    assert not cenario.propor_sg(robo, relatorio(quando=agora))        # preço ainda no início
    robo.grid.ex.definir_preco("BTCUSDT", D(50200))
    assert not cenario.propor_sg(robo, relatorio("regras", agora))     # regras nunca propõem
    sg = robo.grid.sg
    assert not cenario.propor_sg(robo, {**relatorio(quando=agora), "correlacao": None})   # sem Ethereum não propõe
    assert cenario.propor_sg(robo, relatorio(quando=agora))
    assert robo.grid.sg == sg and robo.grid.proposta_sg                # só propõe
    robo.grid.responder_proposta(robo.grid.proposta_sg["evento_id"], False, robo.grid.operacao_id, D(50200))
    assert not cenario.propor_sg(robo, relatorio(quando=agora))        # sem repetir no mesmo dia


def test_ciclo_gera_e_guarda(con, monkeypatch):
    monkeypatch.setattr(cenario, "_agora", lambda: AGORA)     # a notícia do RSS tem data fixa
    robo = Robo(con)
    asyncio.run(cenario.ciclo(robo, None, baixar=velas, cliente_rss=Cliente(Resp(RSS)), baixar_calendario=lambda: []))
    u = cenario.ultimo(con)
    assert u["autor"] == "regras" and u["fonte"] == "Investing.com"


def test_ia_falhou_tenta_de_novo(con):
    cenario.salvar(con, {**relatorio("gemini"), "aviso_ia": "x"})
    assert cenario.precisa_gerar(con, "gemini", AGORA, partida=True)
    assert not cenario.precisa_gerar(con, "gemini", AGORA + 60_000)
    assert cenario.precisa_gerar(con, "gemini", AGORA + cenario.NOVA_TENTATIVA_MS)


def test_sem_internet_nao_vira_alarme(con):
    def caiu(*_):
        raise httpx.ConnectError("x")
    asyncio.run(cenario.ciclo(Robo(con), None, baixar=caiu))
    assert cenario.ultimo(con) is None
    assert con.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0


def test_economia_filtrada_datas_na_pergunta_e_sem_se_duplicado():
    rss = lambda titulo, n: f"<rss><channel><item><title>{titulo}</title><link>https://e.com/{n}</link><pubDate>2026-12-21 14:00:00</pubDate></item></channel></rss>".encode()
    macro = coleta.coletar_macro(AGORA, Cliente(Resp(rss("Fed mantém juros", 1)), Resp(rss("Cacau sobe", 2))))
    assert [m["titulo"] for m in macro] == ["Fed mantém juros"]
    p = cenario.montar_pergunta(cenario.mercado(velas), [], macro, AGORA)
    assert "[21/12 11:00] Fed mantém juros" in p
    d = ia.validar({**BOA, "cenarios": [{"se": "Se o preço subir", "entao": "Então a grade vende"}] * 2})
    assert d["cenarios"][0] == {"se": "o preço subir", "entao": "a grade vende"}


def test_gemini_lotado_usa_o_modelo_reserva():
    corpo = {"steps": [{"content": [{"text": json.dumps(BOA)}]}]}
    c = Cliente(Resp(status=503), Resp(corpo=corpo))
    assert ia.gemini("p", "chave", "grande", c)["vies"] == "alta" and len(c.urls) == 2


def test_marcar_todas_como_lidas_respeita_o_limite(tmp_path):
    from backend.db import database
    from backend.notifications import central
    con = database.conectar(tmp_path / "l.db")
    database.iniciar(con)
    con.executemany("INSERT INTO events (tempo_ms, nivel, tipo, mensagem) VALUES (?, 'informativo', 'x', 'm')", [(i,) for i in range(60)])
    central.marcar_todas_lidas(con, 59)
    assert [r["id"] for r in central.listar(con, so_nao_lidas=True)] == [60]


def test_pedido_do_botao_refaz_o_relatorio_na_hora(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from backend.analysis import cenario
    from backend.db import database
    con = database.conectar(tmp_path / "n.db")
    database.iniciar(con)
    agora = cenario._agora()
    cenario.salvar(con, {"gerado_ms": agora, "provedor_pedido": "nenhum", "resumo": ["velho"], "fonte": "F", "noticias": [{"titulo": "a"}], "vies": "lateral"})
    monkeypatch.setattr(cenario, "montar", lambda *a, **k: {"gerado_ms": agora + 1, "provedor_pedido": "nenhum", "autor": "regras",
                                                            "resumo": ["novo"], "fonte": None, "noticias": [], "vies": "lateral"})
    robo = SimpleNamespace(con=con, grid=None)
    asyncio.run(cenario.ciclo(robo, None))
    assert cenario.ultimo(con)["resumo"] == ["velho"]          # sem pedido e sem prazo vencido
    cenario.gravar_ajuste(con, "cenario_pedido", "1")
    asyncio.run(cenario.ciclo(robo, None))                     # o pedido não espera o minuto
    u = cenario.ultimo(con)
    assert u["resumo"] == ["novo"] and u["noticias"] == [{"titulo": "a"}]
    assert cenario.ajuste(con, "cenario_pedido", "0") == "0"


def test_calendario_filtra_usa_cache_e_cai_na_lista_fixa(tmp_path):
    import asyncio
    import datetime as dt
    import json
    from backend.analysis import cenario
    from backend.db import database
    from backend.news import calendario
    corpo = json.dumps([{"title": "CPI m/m", "country": "USD", "impact": "High", "date": "2027-01-13T08:30:00-05:00"},
                        {"title": "Fraco", "country": "USD", "impact": "Low", "date": "2027-01-13T08:30:00-05:00"},
                        {"title": "Europa", "country": "EUR", "impact": "High", "date": "2027-01-13T08:30:00-05:00"}]).encode()
    assert [e["titulo"] for e in calendario.ler(corpo)] == ["CPI m/m"]
    ms = lambda s: int(dt.datetime.fromisoformat(s).timestamp() * 1000)
    assert calendario.fixos()[0]["tempo_ms"] == ms("2027-01-27T16:00:00-03:00")      # 14:00 de NY no inverno
    assert calendario.fixos()[1]["tempo_ms"] == ms("2027-03-17T15:00:00-03:00")      # e no horário de verão
    con = database.conectar(tmp_path / "c.db")
    database.iniciar(con)
    pedidos = []

    def bom():
        pedidos.append(1)
        return calendario.ler(corpo)

    def ruim():
        raise OSError("fora do ar")
    agora = ms("2027-01-12T12:00:00-03:00")
    fonte, ev = asyncio.run(calendario.proximos(con, agora, bom))
    assert (fonte, [e["titulo"] for e in ev]) == ("Forex Factory", ["CPI m/m"])
    asyncio.run(calendario.proximos(con, agora + 3600_000, bom))
    assert len(pedidos) == 1                                                          # dentro das 12 h vale o cache
    fonte, ev = asyncio.run(calendario.proximos(con, ms("2027-01-26T12:00:00-03:00"), ruim))
    assert (fonte, len(ev)) == ("lista fixa", 1)
    m = {"preco": 45000, "suporte": None, "resistencia": None, "vies": "lateral", "var_24h": "0%", "var_7d": "0%"}
    assert "Fed" in cenario.por_regras(m, ev)["resumo"][2]
    assert "Fed" in cenario.montar_pergunta(m, [], [], agora, ev)


def test_explicacao_dos_eventos_so_entra_se_a_contagem_bater():
    base = {"resumo": ["r"], "vies": "lateral", "estrategia": "conservador", "porque_estrategia": "p",
            "cenarios": [{"se": "a", "entao": "b"}, {"se": "c", "entao": "d"}]}
    assert ia.validar(base)["agenda"] == []
    assert ia.validar({**base, "agenda": ["Inflação dos EUA"]})["agenda"] == ["Inflação dos EUA"]
