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


def _pct(alvo: D, preco: D) -> D:
    """Distância em % de `alvo` até `preco` (positivo = alvo acima do preço)."""
    return (alvo / preco - 1) * 100


def _marcos(g, p: D) -> dict:
    """Onde o preço está entre Stop-Loss e Stop-Gain, mais a próxima compra e venda. Só leitura."""
    niveis = _niveis(g)
    compras = [n for n in niveis if n["lado"] == "BUY"]
    vendas = [n for n in niveis if n["lado"] == "SELL"]
    for n in niveis:
        n["dist_pct"] = _pct(n["preco"], p)
    barra = None
    if g.sl and g.sg and g.sg > g.sl:
        barra = {"sl": g.sl, "sg": g.sg, "preco": p, "sl_pct": _pct(g.sl, p), "sg_pct": _pct(g.sg, p),
                 "pos": min(max((p - g.sl) / (g.sg - g.sl), D(0)), D(1))}
    return {"niveis": niveis, "proxima_compra": max(compras, key=lambda n: n["preco"], default=None),
            "proxima_venda": min(vendas, key=lambda n: n["preco"], default=None), "barra": barra}


def historico(con, lado: str | None = None, limite: int = 100) -> list[dict]:
    """Execuções (mais novas primeiro): hora, lado, preço, quantidade, valor e taxa."""
    q = ("SELECT f.executado_em AS tempo_ms, o.lado, f.preco, f.quantidade, f.taxa, f.moeda_taxa, o.degrau "
         "FROM fills f JOIN orders o ON o.id = f.order_id")
    args: list = []
    if lado:
        q += " WHERE o.lado = ?"
        args.append(lado)
    linhas = con.execute(q + " ORDER BY f.id DESC LIMIT ?", (*args, limite)).fetchall()
    return _texto([{**dict(l), "valor": D(l["preco"]) * D(l["quantidade"]), "tipo": "mercado" if l["degrau"] is None else "grade"}
                   for l in linhas])


def curva(con, maximo: int = 200) -> list[dict]:
    """Série do ganho em moeda, no máximo `maximo` pontos (pega 1 a cada N para caber)."""
    linhas = con.execute("SELECT tempo_ms, ganho, preco FROM serie_ganho ORDER BY tempo_ms").fetchall()
    passo = max(1, -(-len(linhas) // maximo))
    amostra = linhas[::passo]
    if linhas and amostra[-1] is not linhas[-1]:
        amostra.append(linhas[-1])
    return [dict(l) for l in amostra]


def estado(con, painel_montado: dict) -> dict:
    """Tudo o que a tela precisa num pedido só."""
    robo = Robo.carregar(con)
    preco, em = preco_e_idade(con)
    cfg = {"converter_lucro": converter_lucro_ligado(con), "telegram_niveis": sorted(central.niveis_telegram(con)),
           "carteira_paper": carteira_paper(con), "modo": "paper"}
    ultimo = con.execute("SELECT MIN(criado_em) FROM orders").fetchone()[0]
    sinal = (painel_montado.get("robo") or {}).get("ultimo_sinal_ms")
    out = {"robo_detalhe": {"modo": "paper", "ultimo_sinal_ms": sinal, "ultima_vela_ms": em, "desde_ms": ultimo},
           "carteira": painel_montado, "config": cfg, "estrategias": ESTRATEGIAS_TELA,
           "mercado": {"preco": preco, "ultima_vela_ms": em}, "grade": None, "decisao": None}
    g = robo.grid
    if g:
        p = g.ex.preco(g.simbolo)
        out["grade"] = {"estrategia": g.estrategia, "estado": g.estado, "operacao_id": g.operacao_id, "p0": g.p0,
                        "sl": g.sl, "sg": g.sg, "espaco": g.espaco, "pausado": g.pausado, **_marcos(g, p),
                        "recompra_limite": bool(g.ordem_avulsa)}
        op = painel_montado.get("operacao") or {}
        moedas = {m["moeda"]: m for m in painel_montado.get("moedas", [])}
        btc, usdt = moedas.get(g.r.moeda_base), moedas.get(g.r.moeda_cotacao)
        out["risco"] = {"pior_queda_pct": op.get("pior_queda_pct"), "ciclos": op.get("ciclos"),
                        "taxas_usdt": (op.get("taxas") or {}).get("equivalente", {}).get("usdt"),
                        "moeda_em_ordens_pct": (D(btc["em_ordens"]) / D(btc["total"]) * 100) if btc and D(btc["total"]) else None,
                        "usdt_livre": usdt["livre"] if usdt else None}
        if g.estado in (PAUSADO_SL, ENCERRADO_SG):
            out["decisao"] = {"origem": g.estado, "operacao_id": g.operacao_id, "opcoes": g.opcoes_decisao(p),
                              "vender_mesmo_assim": g.opcao_vender_mesmo_assim() if g.estado == ENCERRADO_SG else None,
                              "resultado_sg": g.resultado_sg}
    return _texto(out)
