"""Indicadores simples sobre listas de Decimal / Vela (da mais antiga para a mais nova).
Todos devolvem None se não houver velas suficientes."""
from decimal import Decimal

from backend.market.candles import Vela


def media_movel(fechamentos: list[Decimal], n: int) -> Decimal | None:
    if len(fechamentos) < n:
        return None
    return sum(fechamentos[-n:]) / n


def rsi(fechamentos: list[Decimal], n: int = 14) -> Decimal | None:
    """RSI de Wilder (0 a 100). Acima de ~70 = esticado para cima; abaixo de ~30 = para baixo."""
    if len(fechamentos) < n + 1:
        return None
    difs = [b - a for a, b in zip(fechamentos, fechamentos[1:])]
    ganho = sum((d for d in difs[:n] if d > 0), Decimal(0)) / n
    perda = sum((-d for d in difs[:n] if d < 0), Decimal(0)) / n
    for d in difs[n:]:
        ganho = (ganho * (n - 1) + max(d, 0)) / n
        perda = (perda * (n - 1) + max(-d, 0)) / n
    if perda == 0:
        return Decimal(100) if ganho > 0 else Decimal(50)
    return 100 - 100 / (1 + ganho / perda)


def atr(velas: list[Vela], n: int = 14) -> Decimal | None:
    """Amplitude média real (Wilder): quanto o preço costuma andar por vela."""
    if len(velas) < n + 1:
        return None
    trs = [max(v.maxima - v.minima, abs(v.maxima - a.fechamento), abs(v.minima - a.fechamento))
           for a, v in zip(velas, velas[1:])]
    valor = sum(trs[:n]) / n
    for tr in trs[n:]:
        valor = (valor * (n - 1) + tr) / n
    return valor


def volatilidade(fechamentos: list[Decimal], n: int = 20) -> Decimal | None:
    """Desvio padrão dos retornos percentuais das últimas n velas (ex.: 0.01 = 1%)."""
    if len(fechamentos) < n + 1:
        return None
    ult = fechamentos[-(n + 1):]
    ret = [(b - a) / a for a, b in zip(ult, ult[1:])]
    media = sum(ret) / n
    return (sum((r - media) ** 2 for r in ret) / n).sqrt()


def suporte_resistencia(velas: list[Vela], preco: Decimal, lado: int = 3):
    """(suporte, resistência): fundo mais próximo abaixo e topo mais próximo acima do preço.
    Topo/fundo = vela cuja máxima/mínima é a maior/menor entre `lado` velas de cada lado."""
    topos, fundos = [], []
    for i in range(lado, len(velas) - lado):
        vizinhas = velas[i - lado:i + lado + 1]
        if velas[i].maxima == max(v.maxima for v in vizinhas):
            topos.append(velas[i].maxima)
        if velas[i].minima == min(v.minima for v in vizinhas):
            fundos.append(velas[i].minima)
    suporte = max((f for f in fundos if f < preco), default=None)
    resistencia = min((t for t in topos if t > preco), default=None)
    return suporte, resistencia
