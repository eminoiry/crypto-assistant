"""Configuração lida do .env. Funciona sem .env e sempre cai em modo simulado."""
import os
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv


def _bool(nome: str, padrao: bool) -> bool:
    return os.getenv(nome, str(padrao)).strip().lower() in ("1", "true", "sim", "yes")


def _caminho(p: str) -> str:
    """Caminho relativo vale a partir da raiz do projeto (evita bancos duplicados)."""
    return str(p if os.path.isabs(p) else Path(__file__).resolve().parents[1] / p)


@dataclass(frozen=True)
class Config:
    trading_mode: str
    binance_testnet: bool
    db_path: str
    fee_mode: str              # decidido (gatilho A): "coin" ou "bnb"
    auto_convert_profit: bool  # decidido (gatilho B); começa desligado
    telegram_pausa_botao: bool  # decidido (gatilho D): único botão do Telegram
    telegram_niveis: str
    grid_espaco: str           # espaço entre degraus (decidido: 1% por padrão, configurável)
    gemini_model: str = "gemini-3.8-flash"
    gemini_key: str = field(default="", repr=False)
    telegram_token: str = field(default="", repr=False)    # segredo: nunca aparece em repr/log
    telegram_chat_id: str = field(default="", repr=False)


def carregar() -> Config:
    load_dotenv()
    modo = os.getenv("TRADING_MODE", "paper").strip().lower()
    return Config(
        # Qualquer valor diferente de "real" vira paper (seguro por padrão).
        trading_mode="real" if modo == "real" else "paper",
        binance_testnet=_bool("BINANCE_TESTNET", True),
        db_path=_caminho(os.getenv("DB_PATH", "data/assistente.db")),
        fee_mode=os.getenv("FEE_MODE", "coin").strip().lower(),
        auto_convert_profit=_bool("AUTO_CONVERT_PROFIT", False),
        telegram_pausa_botao=_bool("TELEGRAM_PAUSA_BOTAO", True),
        telegram_niveis=os.getenv("TELEGRAM_NIVEIS", "critico,importante"),
        grid_espaco=os.getenv("GRID_ESPACO", "0.01").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip(),
        gemini_key=os.getenv("GEMINI_API_KEY", "").strip(),
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
    )
