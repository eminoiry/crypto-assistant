"""Correlação Bitcoin x Ethereum (Fase 10): andam juntos? Qual está barato em relação ao outro?
Só contas sobre velas de 4 h; não opera ETH e não toca no banco."""
import statistics

JANELAS = {"7d": 42, "30d": 180, "90d": 540}   # em velas de 4 h
DESVIO_RELEVANTE = 1.0     # desvios-padrão longe da média para chamar de barato/caro
TAXA = 0.001               # por negócio (paper). Ida e volta = 4 negócios, porque os pares são em USDT


def _retornos(f: list[float]) -> list[float]:
    return [b / a - 1 for a, b in zip(f, f[1:])]


def _correlacao(a: list[float], b: list[float]) -> float | None:
    try:
        return round(statistics.correlation(a, b), 2)
    except statistics.StatisticsError:        # série parada
        return None


def calcular(btc: list, eth: list) -> dict:
    """Recebe velas dos dois pares; usa só as fechadas e presentes nos dois. Levanta ValueError se faltar histórico."""
    por_hora = {v.abertura_ms: float(v.fechamento) for v in eth if v.fechada}
    pares = [(float(v.fechamento), por_hora[v.abertura_ms]) for v in btc if v.fechada and v.abertura_ms in por_hora]
    maior = max(JANELAS.values()) + 1
    if len(pares) < maior:
        raise ValueError("histórico curto para a correlação")
    pares = pares[-maior:]
    b, e = [p[0] for p in pares], [p[1] for p in pares]
    rb, re_ = _retornos(b), _retornos(e)
    razoes = [y / x for x, y in pares]        # quantos BTC vale 1 ETH
    razao, media, desvio = razoes[-1], statistics.fmean(razoes), statistics.pstdev(razoes)
    z = (razao - media) / desvio if desvio > media * 1e-9 else 0.0
    barata = "ETH" if z <= -DESVIO_RELEVANTE else "BTC" if z >= DESVIO_RELEVANTE else None
    troca = None
    if barata:
        cara = "BTC" if barata == "ETH" else "ETH"
        # Sai da moeda cara, volta quando a razão retornar à média: unidades a mais da moeda de saída
        ganho = (max(media / razao, razao / media) * (1 - TAXA) ** 4 - 1) * 100
        if ganho > 0:
            troca = {"de": cara, "para": barata, "ganho_pct": round(ganho, 1)}
    return {"janelas": {k: _correlacao(rb[-n:], re_[-n:]) for k, n in JANELAS.items()},
            "razao": round(razao, 5), "razao_media": round(media, 5),
            "desvio_pct": round((razao / media - 1) * 100, 1), "z": round(z, 2), "barata": barata, "troca": troca,
            "eth_7d_pct": round((e[-1] / e[-43] - 1) * 100, 1)}


def confirma_alta(c: dict | None) -> bool:
    """Regra para propor subir o Stop-Gain: os dois andam juntos, o ETH subiu na semana e o BTC não está caro."""
    if not c:
        return False
    junto = c["janelas"]["30d"]
    return junto is not None and junto >= 0.6 and c["eth_7d_pct"] > 0 and c["barata"] != "ETH"
