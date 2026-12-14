"""Velas (candles): modelo, leitura da Binance (REST e WebSocket) e gravação no banco."""
from dataclasses import dataclass
import time
from decimal import Decimal

INTERVALOS = ("1m", "15m", "1h", "4h", "1d")


@dataclass(frozen=True)
class Vela:
    simbolo: str
    intervalo: str
    abertura_ms: int
    abertura: Decimal
    maxima: Decimal
    minima: Decimal
    fechamento: Decimal
    volume: Decimal
    fechada: bool = True


def de_rest(simbolo: str, intervalo: str, linha: list, agora_ms: int | None = None) -> Vela:
    """Linha do endpoint /api/v3/klines. Só é 'fechada' se já passou o horário de fechamento
    (a última vela devolvida ainda está em andamento)."""
    agora_ms = int(time.time() * 1000) if agora_ms is None else agora_ms
    return Vela(simbolo, intervalo, int(linha[0]), Decimal(linha[1]), Decimal(linha[2]),
                Decimal(linha[3]), Decimal(linha[4]), Decimal(linha[5]), int(linha[6]) < agora_ms)


def de_websocket(msg: dict) -> Vela | None:
    """Mensagem do stream <par>@kline_<intervalo>. Devolve None se não for uma vela."""
    d = msg.get("data", msg)
    if d.get("e") != "kline":
        return None
    k = d["k"]
    return Vela(k["s"], k["i"], int(k["t"]), Decimal(k["o"]), Decimal(k["h"]),
                Decimal(k["l"]), Decimal(k["c"]), Decimal(k["v"]), bool(k["x"]))


def salvar(con, velas: list[Vela]) -> None:
    """Grava (ou atualiza) velas; a vela aberta é regravada a cada tique."""
    con.executemany(
        "INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?,?,?)",
        [(v.simbolo, v.intervalo, v.abertura_ms, str(v.abertura), str(v.maxima), str(v.minima),
          str(v.fechamento), str(v.volume), int(v.fechada)) for v in velas])
    con.commit()


def ler(con, simbolo: str, intervalo: str, limite: int = 500) -> list[Vela]:
    """Últimas `limite` velas, da mais antiga para a mais nova."""
    linhas = con.execute(
        "SELECT * FROM candles WHERE simbolo=? AND intervalo=? ORDER BY abertura_ms DESC LIMIT ?",
        (simbolo, intervalo, limite)).fetchall()
    return [Vela(r["simbolo"], r["intervalo"], r["abertura_ms"], Decimal(r["abertura"]),
                 Decimal(r["maxima"]), Decimal(r["minima"]), Decimal(r["fechamento"]),
                 Decimal(r["volume"]), bool(r["fechada"])) for r in reversed(linhas)]
