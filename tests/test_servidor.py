import base64

from fastapi.testclient import TestClient

from backend.api.main import app
from test_fase8_api import PEDIDO, api, motor  # noqa: F401 - fixture
from backend.db import database
from backend.engine.robo import Robo
from backend.engine.servico import resumo_saude


def _basic(senha):
    return {"authorization": "Basic " + base64.b64encode(f"eu:{senha}".encode()).decode()}


def test_sem_senha_so_a_propria_maquina():
    c = TestClient(app, base_url="http://192.168.0.9:8000")
    assert c.get("/health").status_code == 400


def test_com_senha_abre_na_rede_e_recusa_outro_site(monkeypatch):
    monkeypatch.setenv("APP_SENHA", "senha-de-teste")
    c = TestClient(app, base_url="http://192.168.0.9:8000")
    assert c.get("/health").status_code == 401
    assert c.get("/health", headers=_basic("errada")).status_code == 401
    assert c.get("/health", headers=_basic("senha-de-teste")).status_code == 200
    fora = _basic("senha-de-teste") | {"origin": "http://evil.example"}
    assert c.post("/cenario/atualizar", headers=fora).status_code == 403
    dentro = _basic("senha-de-teste") | {"origin": "http://192.168.0.9:8000"}
    assert c.post("/cenario/atualizar", headers=dentro).status_code == 200


def test_resumo_de_saude_sem_valores(tmp_path):
    con = database.conectar(str(tmp_path / "a.db"))
    database.iniciar(con)

    class Feed:
        def atualizado(self):
            return False

    texto = resumo_saude(Robo(con), Feed(), 7200)
    assert "há 2 h" in texto and "Preço chegando: NÃO" in texto and "Sem operação" in texto
    assert "USDT" not in texto and "BTC" not in texto


def test_resumo_de_saude_com_operacao_aberta(api):
    c, con = api
    c.post("/operacao/iniciar", json=PEDIDO)
    robo = motor(con)

    class Feed:
        def atualizado(self):
            return True

    texto = resumo_saude(robo, Feed(), 3600)
    assert "Operação: OPERANDO. Ordens abertas: 6. Ciclos: 0." in texto and "Preço chegando: sim" in texto
