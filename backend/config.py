"""Configuração lida do .env. Funciona sem .env e sempre cai em modo simulado."""
import os
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv


def _caminho(p: str) -> str:
    """Caminho relativo vale a partir da raiz do projeto (evita bancos duplicados)."""
    return str(p if os.path.isabs(p) else Path(__file__).resolve().parents[1] / p)


@dataclass(frozen=True)
class Config:
    trading_mode: str
    db_path: str
    telegram_niveis: str
    grid_espaco: str           # espaço entre degraus (decidido: 1% por padrão, configurável)
    gemini_model: str = "gemini-3.8-flash"
    gemini_key: str = field(default="", repr=False)
    telegram_token: str = field(default="", repr=False)    # segredo: nunca aparece em repr/log
    telegram_chat_id: str = field(default="", repr=False)
    binance_key: str = field(default="", repr=False)
    binance_secret: str = field(default="", repr=False)
    grid_espaco_spqvj: str = "0.05"   # o SPQVJ tem padrão próprio, mais largo (D-044)
    saude_horas: float = 0.0       # resumo de saúde no Telegram a cada N horas (0 = desligado)


def carregar() -> Config:
    load_dotenv()
    modo = os.getenv("TRADING_MODE", "paper").strip().lower()
    modo = modo if modo in ("testnet", "real") else "paper"   # qualquer outra coisa vira paper (seguro por padrão)
    banco = os.getenv("DB_PATH", "data/assistente.db")
    if modo == "testnet":   # nunca no mesmo banco da simulação
        base, ext = os.path.splitext(banco)
        banco = f"{base}-testnet{ext or '.db'}"
    return Config(
        trading_mode=modo,
        db_path=_caminho(banco),
        telegram_niveis=os.getenv("TELEGRAM_NIVEIS", "critico,importante"),
        grid_espaco=os.getenv("GRID_ESPACO", "0.01").strip(),
        grid_espaco_spqvj=os.getenv("GRID_ESPACO_SPQVJ", "0.05").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip(),
        gemini_key=os.getenv("GEMINI_API_KEY", "").strip(),
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        binance_key=os.getenv("BINANCE_API_KEY", "").strip(),
        binance_secret=os.getenv("BINANCE_API_SECRET", "").strip(),
        saude_horas=float(os.getenv("SAUDE_HORAS") or 0),
    )
