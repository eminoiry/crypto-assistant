"""Os testes nunca herdam o modo nem as chaves do .env (load_dotenv não sobrescreve o que já está definido)."""
import os

os.environ.update(TRADING_MODE="paper", BINANCE_API_KEY="", BINANCE_API_SECRET="", APP_SENHA="")

from starlette.testclient import TestClient

_original = TestClient.__init__


def _local(self, app, base_url="http://127.0.0.1:8000", **kw):   # a API só atende a própria máquina
    _original(self, app, base_url, **kw)


TestClient.__init__ = _local

import pytest

from backend.exchange import binance


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch):      # o prazo real é de segundos; o teste do pedido atrasado o religa
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0, raising=False)
