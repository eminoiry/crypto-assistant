import os
from decimal import Decimal
from fastapi.testclient import TestClient
from backend import config
from backend.db import database
from backend.api.main import app


def test_db_idempotente():
    con = database.conectar(":memory:")
    database.iniciar(con)
    database.iniciar(con)
    assert con.execute("PRAGMA user_version").fetchone()[0] == len(database.MIGRACOES)


def test_decimal_ida_e_volta():
    con = database.conectar(":memory:")
    database.iniciar(con)
    valor = Decimal("0.00012345")
    con.execute("INSERT INTO settings VALUES ('x', ?)", (str(valor),))
    lido = database.para_decimal(con.execute("SELECT valor FROM settings").fetchone()[0])
    assert lido == valor


def test_config_sem_env_e_paper(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)  # ignora .env real
    monkeypatch.delenv("TRADING_MODE", raising=False)
    assert config.carregar().trading_mode == "paper"
    monkeypatch.setenv("TRADING_MODE", "qualquer")
    assert config.carregar().trading_mode == "paper"


def test_health():
    r = TestClient(app).get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_db_path_absoluto(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("DB_PATH", raising=False)
    assert os.path.isabs(config.carregar().db_path)
