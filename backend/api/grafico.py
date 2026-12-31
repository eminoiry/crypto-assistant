"""Velas para o gráfico da tela + indicadores simples (Bollinger, suportes e resistências).
Tudo em Decimal e devolvido como texto; a tela só desenha. Dado público da Binance, sem enviar nada do usuário."""
import time
from decimal import Decimal as D

from backend.market import feed

INTERVALOS = ("1m", "5m", "15m", "1h", "4h", "1d")
_cache: dict = {}   # (símbolo, intervalo) -> (quando, velas); evita bater na Binance a cada atualização da tela
TTL_S = 10


def bollinger(fechamentos: list[D], n: int = 20, k: int = 2) -> list[dict | None]:
    """Média móvel de n velas ± k desvios. As primeiras n-1 velas não têm banda (None)."""
    saida: list[dict | None] = []
    for i in range(len(fechamentos)):
        if i + 1 < n:
            saida.append(None)
            continue
        janela = fechamentos[i + 1 - n:i + 1]
        media = sum(janela) / n
        desvio = (sum((x - media) ** 2 for x in janela) / n).sqrt()
        saida.append({"meio": media, "alta": media + k * desvio, "baixa": media - k * desvio})
    return saida


def suportes_resistencias(velas, janela: int = 3, tolerancia: D = D("0.003"), maximo: int = 2) -> dict:
    """Topos e fundos locais (maior/menor entre `janela` velas de cada lado), juntando os que ficam a menos de 0,3%.
    Devolve os `maximo` mais próximos do preço atual: resistências acima, suportes abaixo."""
    topos, fundos = [], []
    for i in range(janela, len(velas) - janela):
        viz = velas[i - janela:i + janela + 1]
        if velas[i].maxima == max(v.maxima for v in viz):
            topos.append(velas[i].maxima)
        if velas[i].minima == min(v.minima for v in viz):
            fundos.append(velas[i].minima)

    def juntar(precos):
        grupos: list[list[D]] = []
        for p in sorted(precos):
            if grupos and p <= grupos[-1][-1] * (1 + tolerancia):
                grupos[-1].append(p)
            else:
                grupos.append([p])
        return [sum(g) / len(g) for g in grupos]

    ultimo = velas[-1].fechamento if velas else None
    if ultimo is None:
        return {"suportes": [], "resistencias": []}
    niveis = juntar(topos + fundos)
    acima = sorted((p for p in niveis if p > ultimo))[:maximo]
    abaixo = sorted((p for p in niveis if p < ultimo), reverse=True)[:maximo]
    return {"suportes": abaixo, "resistencias": acima}


def baixar(simbolo: str, intervalo: str, limite: int, agora=time.monotonic, baixar_fn=None):
    chave = (simbolo, intervalo)
    achou = _cache.get(chave)
    if achou and agora() - achou[0] < TTL_S and len(achou[1]) >= limite:
        return achou[1][-limite:]
    velas = (baixar_fn or feed.baixar_historico)(simbolo, intervalo, max(limite, 100))
    _cache[chave] = (agora(), velas)
    return velas[-limite:]


def montar(simbolo: str, intervalo: str, limite: int = 96, baixar_fn=None) -> dict:
    """Velas e indicadores. Os indicadores usam 100 velas (as bandas precisam de 20 antes da primeira)."""
    velas = baixar(simbolo, intervalo, limite, baixar_fn=baixar_fn)
    banda = bollinger([v.fechamento for v in velas])
    return {"intervalo": intervalo,
            "velas": [{"t": v.abertura_ms, "a": v.abertura, "max": v.maxima, "min": v.minima, "f": v.fechamento,
                       "fechada": v.fechada} for v in velas],
            "bollinger": banda, **suportes_resistencias(velas)}
