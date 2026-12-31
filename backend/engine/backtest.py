"""Backtest: roda a estratégia sobre velas históricas na exchange simulada e relata em MOEDA.
Suposição (documentada): dentro de cada vela o preço faz O→L→H→C se ela fechou em alta
e O→H→L→C se fechou em baixa (caminho pessimista/plausível; velas não dizem a ordem real)."""
from decimal import Decimal as D

from backend.exchange.base import ErroOrdem, RegrasPar
from backend.exchange.paper import PaperExchange
from backend.strategies.conservador import Conservador

REGRAS_BTC = RegrasPar("BTCUSDT", "BTC", "USDT", D("0.01"), D("0.00001"), D("0.00001"), D("5"))


def caminho(v) -> list[D]:
    return [v.abertura, v.minima, v.maxima, v.fechamento] if v.fechamento >= v.abertura \
        else [v.abertura, v.maxima, v.minima, v.fechamento]


def rodar(velas, qtd_btc: D, usdt: D, classe=Conservador, espaco=D("0.05"), taxa=D("0.001"), regras=REGRAS_BTC,
          apos_sl: str = "parar", apos_sg: str = "parar", **kw):
    """apos_sl / apos_sg: "parar" encerra o teste; "reiniciar" refaz a grade no preço atual
    (no SG antes recompra moeda com o USDT gerado pelas vendas), se o robô tiver saldo para isso."""
    p0 = velas[0].abertura
    ex = PaperExchange({regras.moeda_base: qtd_btc, regras.moeda_cotacao: usdt}, [regras], {regras.simbolo: p0}, taxa)
    g = classe(ex, regras.simbolo, qtd_btc, usdt, espaco, **kw)
    g.iniciar(p0)
    pico, pior_queda, reinicios, parou_em, motivo = g.patrimonio_em_moeda(p0), D(0), 0, None, "operou até o fim"
    pico_usd, pior_queda_usd = g.base_robo * p0 + g.quote_robo, D(0)
    for v in velas:
        if parou_em is None:
            for preco in caminho(v):
                g.tick(preco, v.abertura_ms)
                if g.estado == "OPERANDO":
                    assert g.invariante_ok(), "grade quebrada"  # pega bugs de gap
                    continue
                if _continuar(g, preco, apos_sl if g.estado == "PAUSADO_SL" else apos_sg):
                    reinicios += 1
                    continue
                politica = apos_sl if g.estado == "PAUSADO_SL" else apos_sg
                parou_em, motivo = v.abertura_ms, g.estado + (" (sem saldo para reiniciar)" if politica == "reiniciar" else "")
                break
        # depois de parar, o robô segura o que tem e continua sendo medido até o fim do período
        eq = g.patrimonio_em_moeda(v.fechamento)
        pico = max(pico, eq)
        pior_queda = max(pior_queda, (pico - eq) / pico)
        usd = g.base_robo * v.fechamento + g.quote_robo
        pico_usd = max(pico_usd, usd)
        pior_queda_usd = max(pior_queda_usd, (pico_usd - usd) / pico_usd)
    preco = velas[-1].fechamento
    return {
        "estado_final": motivo, "parou_em_ms": parou_em, "preco_inicial": p0, "preco_final": preco, "reinicios": reinicios,
        "moeda_inicial": qtd_btc, "moeda_final": g.base_robo,
        "patrimonio_em_moeda_final": g.patrimonio_em_moeda(preco),
        "patrimonio_segurando": g.base_total0 + g.quote_total0 / preco,
        "ganho_vs_segurar_em_moeda": g.lucro_total_em_moeda(preco),     # segurando moeda + USDT parado
        # segurando TUDO em moeda desde o início (compra a moeda com o USDT no 1º dia): comparação mais dura
        "ganho_vs_tudo_em_moeda": g.patrimonio_em_moeda(preco) - (g.base_total0 + g.quote_total0 / p0),
        "ciclos": g.ciclos_total(), "taxas": g.taxas_total(), "pior_queda_pct": pior_queda * 100, "pior_queda_usdt_pct": pior_queda_usd * 100,
    }


def _continuar(g, preco, politica: str) -> bool:
    """Aplica a política depois de SL/SG. True se a grade voltou a operar."""
    if politica != "reiniciar":
        return False
    try:
        if g.estado == "ENCERRADO_SG":   # SG deixa USDT no lugar de moeda: recompra com o gerado pelas vendas
            op = {o["id"]: o for o in g.opcoes_decisao(preco)}["recomprar_mercado"]
            if op["viavel"]:
                g.decidir("recomprar_mercado", preco, confirmado=True)
        g.decidir("reiniciar", preco, confirmado=True)
        return True
    except ErroOrdem:
        return False
