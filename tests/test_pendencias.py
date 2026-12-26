"""Cobre correções que não tinham teste próprio (CRYP-26, CRYP-39)."""
import asyncio
import datetime as dt
import runpy
import sys
import time

import pytest
from test_fase5 import banco, evento, tg_falso
from test_fase8_api import PEDIDO, api, motor  # noqa: F401 - fixture

from backend.analysis.cenario import FUSO
from backend.api import leitura
from backend.db import database
from backend.notifications import central
from backend.strategies import grid_base as gb


def test_tela_respeita_telegram_niveis_do_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_NIVEIS", "critico")
    assert leitura.estado(banco(), {})["config"]["telegram_niveis"] == ["critico"]


def test_relatorio_usa_o_banco_da_simulacao_mesmo_em_testnet(monkeypatch):
    class Parou(Exception):
        pass

    def conectar(caminho):
        raise Parou(caminho)

    monkeypatch.setenv("TRADING_MODE", "testnet")
    monkeypatch.setattr(database, "conectar", conectar)
    monkeypatch.setattr(sys, "argv", ["relatorio_simulacao.py"])
    with pytest.raises(Parou) as e:
        runpy.run_path("scripts/relatorio_simulacao.py")
    assert str(e.value).endswith("data/assistente.db")


def test_hora_do_aviso_atrasado_e_a_de_brasilia(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    try:
        con, enviadas = banco(), []
        evento(con, "critico", "a")
        central.rotear(con)
        quando = int(time.time() * 1000) - 10 * 60 * 1000
        con.execute("UPDATE events SET tempo_ms=?", (quando,))
        con.commit()
        asyncio.run(tg_falso(enviadas).enviar_pendentes(con))
        assert enviadas[0][1]["text"].startswith(f"[{dt.datetime.fromtimestamp(quando / 1000, FUSO):%H:%M}] ")
    finally:
        monkeypatch.undo()
        time.tzset()


def test_partida_sem_internet_espera_e_chave_recusada_encerra(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from backend.exchange import binance

    robo = runpy.run_path("scripts/rodar_robo.py", run_name="ensaio")
    falhas, esperas = [binance.Incerto("x"), binance.Incerto("x")], []

    class Ex:
        def __init__(self, *a):
            pass

        carregar = classmethod(lambda cls, *a: None)
        salvar = lambda self, con: None

        def conectar(self):
            if falhas:
                raise falhas.pop(0)

    monkeypatch.setattr(binance, "ler_regras", lambda *a: None)
    monkeypatch.setattr(binance, "BinanceExchange", Ex)
    monkeypatch.setattr(time, "sleep", esperas.append)
    cfg = SimpleNamespace(binance_key="k", binance_secret="s")
    assert isinstance(robo["preparar_testnet"](cfg, None), Ex) and esperas == [5, 10]
    falhas.append(binance.Recusa(-2015, "Invalid API-key"))
    with pytest.raises(SystemExit):
        robo["preparar_testnet"](cfg, None)
    assert esperas == [5, 10]


def test_estado_mostra_o_valor_da_recompra_pendente(api):      # CRYP-37
    from decimal import Decimal as D

    c, con = api
    c.post("/operacao/iniciar", json=PEDIDO)
    g = motor(con).grid
    assert c.get("/estado").json()["grade"]["recompra_limite"] is None
    g.quote_total0 -= D(1000)                     # simula USDT gerado pelas vendas
    g.estado = gb.ENCERRADO_SG
    g.decidir("recomprar_limite", D("50000"), confirmado=True)
    g.salvar()
    r = c.get("/estado").json()["grade"]["recompra_limite"]
    assert D(r["valor"]) == D(r["preco"]) * D(r["quantidade"]) and D(r["valor"]) > 900
