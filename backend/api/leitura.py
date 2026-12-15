"""Leituras para a tela (só lê o banco; quem altera o robô é o motor). Números sempre em texto."""
import time
from decimal import Decimal as D, ROUND_CEILING

from backend.engine.robo import Robo, carteira_paper, converter_lucro_ligado
from backend.notifications import central
from backend.portfolio.painel import _texto
from backend.strategies.grid_base import ENCERRADO_SG, PAUSADO_SL

ESTRATEGIAS_TELA = [
    {"id": "conservador", "nome": "Conservador", "resumo": "Stops fixos. Foco em preservar a sua moeda."},
    {"id": "agressivo", "nome": "Agressivo", "resumo": "O Stop-Loss sobe com o lucro. O Stop-Gain só sobe com a sua aprovação."},
    {"id": "spqvj", "nome": "SPQVJ", "resumo": "Para alta constante: só compra, acompanha a subida e volta ao Conservador se cair."},
]


def preco_e_idade(con, simbolo="BTCUSDT"):
    l = con.execute("SELECT abertura_ms, fechamento FROM candles WHERE simbolo=? AND intervalo='1m' "
                    "ORDER BY abertura_ms DESC LIMIT 1", (simbolo,)).fetchone()
    return (D(l["fechamento"]), int(l["abertura_ms"])) if l else (None, None)


def sugestao_usdt(con, qtd: D) -> D | None:
    """Valor sugerido para reservar em USDT: a quantidade × preço atual, arredondado para cima (campo editável)."""
    p, _ = preco_e_idade(con)
    return (qtd * p).to_integral_value(rounding=ROUND_CEILING) if p else None


def _niveis(g):
    saida = []
    for k in sorted(g.niveis, reverse=True):
        n = g.niveis[k]
        if not (n.ordem or n.pend):
            continue
        lado = n.lado or n.pend["lado"]
        item = {"degrau": k, "lado": lado, "preco": g._preco(k, lado), "pendente": bool(n.pend)}
        if n.ordem:
            o = g.ex.ordem(n.ordem)
            item.update(quantidade=o.quantidade, executada=o.executada)
        else:
            item["quantidade"] = D(n.pend["qtd"])
        saida.append(item)
    return saida


def estado(con, painel_montado: dict) -> dict:
    """Tudo o que a tela precisa num pedido só."""
    robo = Robo.carregar(con)
    preco, em = preco_e_idade(con)
    cfg = {"converter_lucro": converter_lucro_ligado(con), "telegram_niveis": sorted(central.niveis_telegram(con)),
           "carteira_paper": carteira_paper(con), "modo": "paper"}
    out = {"carteira": painel_montado, "config": cfg, "estrategias": ESTRATEGIAS_TELA,
           "mercado": {"preco": preco, "ultima_vela_ms": em}, "grade": None, "decisao": None}
    g = robo.grid
    if g:
        p = g.ex.preco(g.simbolo)
        out["grade"] = {"estrategia": g.estrategia, "estado": g.estado, "operacao_id": g.operacao_id, "p0": g.p0,
                        "sl": g.sl, "sg": g.sg, "espaco": g.espaco, "pausado": g.pausado, "niveis": _niveis(g),
                        "recompra_limite": bool(g.ordem_avulsa)}
        if g.estado in (PAUSADO_SL, ENCERRADO_SG):
            out["decisao"] = {"origem": g.estado, "operacao_id": g.operacao_id, "opcoes": g.opcoes_decisao(p),
                              "vender_mesmo_assim": g.opcao_vender_mesmo_assim() if g.estado == ENCERRADO_SG else None,
                              "resultado_sg": g.resultado_sg}
    return _texto(out)
