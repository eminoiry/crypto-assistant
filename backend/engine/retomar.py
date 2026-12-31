"""Retomada após queda do robô/PC: repassa pelo grid as velas de 1m que ficaram para trás,
na mesma ordem do backtest (O-L-H-C ou O-H-L-C), para as ordens que o mercado cruzou serem executadas."""
from backend.engine.backtest import caminho


def repor_perdidas(grid, velas) -> int:
    """Processa as velas FECHADAS mais novas que a última já vista. Devolve quantas foram repassadas."""
    n = 0
    for v in sorted(velas, key=lambda x: x.abertura_ms):
        if v.abertura_ms <= grid.ultima_vela_ms or not v.fechada:
            continue
        for preco in caminho(v):
            grid.tick(preco, v.abertura_ms)
        grid.ultima_vela_ms = v.abertura_ms
        n += 1
    grid.salvar()
    return n


def marcar_inicio(grid, agora_ms: int) -> None:
    """Início NOVO: só valem as velas a partir de agora. Sem isto, a primeira conexão repassava pela grade as ~1000
    velas de histórico anteriores ao início (a grade 'operava' no passado e inflava o resultado)."""
    grid.ultima_vela_ms = agora_ms // 60000 * 60000
