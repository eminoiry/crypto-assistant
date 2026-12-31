"""Painel de carteira (plano 6.5 e 9.2). SÓ EXIBIÇÃO: lê o banco, nunca altera o robô.
Destaque = quantidade de moeda e sua evolução. USDT e BRL entram só como referência (rótulo no campo)."""
import json
import time
from decimal import Decimal

import httpx

from backend.engine.backtest import REGRAS_BTC
from backend import exchange
from backend.strategies import ESTRATEGIAS

ROBO_ATIVO_S = 90          # heartbeat do motor é gravado a cada ~30 s


class Cotacao:
    """USDT→BRL pela API pública da Binance, com cache. Se falhar, devolve o último valor marcado como velho."""

    def __init__(self, cliente=httpx, ttl_s: float = 60.0):
        self.cliente, self.ttl_s = cliente, ttl_s
        self.valor: Decimal | None = None
        self.em: float = 0.0          # quando o valor foi lido
        self.tentado: float = 0.0     # última tentativa, mesmo que tenha falhado

    def usdt_brl(self) -> tuple[Decimal | None, bool]:
        """(cotação, velha?). None se nunca conseguiu."""
        if time.time() - self.tentado > self.ttl_s:     # fonte fora do ar não é consultada a cada pedido
            self.tentado = time.time()
            try:
                r = self.cliente.get("https://api.binance.com/api/v3/ticker/price", params={"symbol": "USDTBRL"}, timeout=5)
                r.raise_for_status()
                self.valor, self.em = Decimal(r.json()["price"]), time.time()
            except Exception:                    # noqa: BLE001 - referência visual: nunca derruba o painel
                pass
        return self.valor, self.valor is not None and time.time() - self.em > self.ttl_s


def _texto(x):
    """Decimal vira texto (o JSON padrão do FastAPI o transformaria em float e perderia precisão)."""
    if isinstance(x, Decimal):
        return format(x, "f")   # nunca notação científica (0E-28)
    if isinstance(x, dict):
        return {k: _texto(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_texto(v) for v in x]
    return x


def atualizar_pior_queda(con, patrimonio: Decimal) -> None:
    """Chamada pelo motor a cada ~30 s com o patrimônio do robô EM MOEDA: guarda o pico e a pior queda desde o pico."""
    l = con.execute("SELECT valor FROM settings WHERE chave='queda'").fetchone()
    pico, pior = (Decimal(x) for x in json.loads(l[0])) if l else (patrimonio, Decimal(0))
    pico = max(pico, patrimonio)
    pior = max(pior, (pico - patrimonio) / pico) if pico > 0 else pior
    con.execute("INSERT OR REPLACE INTO settings VALUES ('queda', ?)", (json.dumps([str(pico), str(pior)]),))


AMOSTRA_MS, GUARDA_MS = 60_000, 7 * 24 * 3600 * 1000


def registrar_ganho(con, ganho: Decimal, preco: Decimal, agora_ms: int) -> None:
    """Uma amostra por minuto do ganho sobre só segurar (alimenta a curva da tela). Guarda 7 dias."""
    ult = con.execute("SELECT MAX(tempo_ms) FROM serie_ganho").fetchone()[0]
    if ult is not None and agora_ms - ult < AMOSTRA_MS:
        return
    con.execute("INSERT OR REPLACE INTO serie_ganho VALUES (?,?,?)", (agora_ms, format(ganho, "f"), format(preco, "f")))
    con.execute("DELETE FROM serie_ganho WHERE tempo_ms < ?", (agora_ms - GUARDA_MS,))


def _ref(usdt: Decimal, brl: Decimal | None) -> dict:
    return {"rotulo": "referência", "usdt": usdt, "brl": usdt * brl if brl else None}


def lucro_da_grade(con, g, preco: Decimal) -> Decimal:
    """Lucro já realizado pelos ciclos fechados da operação atual, em MOEDA ao preço atual (casamento FIFO).
    A moeda do início conta como comprada ao preço inicial; taxa na moeda encarece a compra, taxa em USDT reduz a venda."""
    lotes = [[g.base0, g.p0]] if g.base0 > 0 else []          # [quantidade, custo unitário em USDT]
    realizado = Decimal(0)
    for f in con.execute("SELECT f.preco, f.quantidade, f.taxa, f.moeda_taxa, o.lado FROM fills f JOIN orders o ON o.id = f.order_id "
                         "WHERE f.id > ? ORDER BY f.id", (g.fill_ini,)):
        p, q, t = Decimal(f["preco"]), Decimal(f["quantidade"]), Decimal(f["taxa"])
        if f["lado"] == "BUY":
            recebido = q - (t if f["moeda_taxa"] == g.r.moeda_base else 0)
            if recebido > 0:
                lotes.append([recebido, p * q / recebido])
            continue
        falta, receita = q, p * q - (t if f["moeda_taxa"] == g.r.moeda_cotacao else 0)
        unit = receita / q
        while falta > 0 and lotes:
            usa = min(falta, lotes[0][0])
            realizado += usa * (unit - lotes[0][1])
            lotes[0][0] -= usa
            falta -= usa
            if lotes[0][0] <= 0:
                lotes.pop(0)
    return realizado / preco


def montar(con, cotacao: Cotacao, agora_ms: int | None = None, regras=REGRAS_BTC) -> dict:
    """Painel como dicionário, com todo número em TEXTO (Decimal). Sem robô/carteira: lista vazia."""
    return _texto(_montar(con, cotacao, agora_ms, regras))


def _montar(con, cotacao, agora_ms, regras) -> dict:
    agora_ms = agora_ms or int(time.time() * 1000)
    ex = exchange.carregar(con, regras)
    hb = con.execute("SELECT valor FROM settings WHERE chave='heartbeat'").fetchone()
    robo = {"ativo": bool(hb) and agora_ms - int(hb[0]) <= ROBO_ATIVO_S * 1000,
            "ultimo_sinal_ms": int(hb[0]) if hb else None}
    if ex is None:
        return {"moedas": [], "robo": robo, "operacao": None}
    regras = ex.regras(regras.simbolo)
    base, quote, simbolo = regras.moeda_base, regras.moeda_cotacao, regras.simbolo
    preco = ex.preco(simbolo)
    brl, brl_velha = cotacao.usdt_brl()
    moedas = []
    for m in (base, quote):
        livre, presa = ex.saldo(m), ex.saldo_preso(m)
        moedas.append({"moeda": m, "total": livre + presa, "livre": livre, "em_ordens": presa,
                       "referencia": _ref((livre + presa) * (preco if m == base else 1), brl)})
    total_usdt = sum((x["referencia"]["usdt"] for x in moedas), Decimal(0))
    painel = {"moedas": moedas, "robo": robo, "preco": preco, "moeda_principal": base,
              "total_referencia": _ref(total_usdt, brl), "brl_velha": brl_velha, "operacao": None}
    l = con.execute("SELECT estrategia FROM bot_state WHERE id=1").fetchone()
    if l:
        g = ESTRATEGIAS[l[0]].restaurar(ex, con, simbolo)
        r = g.resumo(preco)
        taxas = r["total"]["taxas"]
        taxas_usdt = sum((v * (preco if m == base else 1) for m, v in taxas.items()), Decimal(0))
        painel["operacao"] = {
            "estrategia": g.estrategia, "estado": g.estado, "pausado": g.pausado,
            "operacao_id": g.operacao_id,          # é ESTE o número que os comandos devem carregar
            "operacoes": r["total"]["operacoes"],   # contagem para exibir (operacao_id + 1)
            # métrica principal, em MOEDA e já líquida de taxas (patrimônio atual − só segurar o capital inicial)
            "ganho_em_moeda": {"moeda": base, "operacao_atual": r["operacao_atual"]["lucro_em_moeda"],
                               "total": r["total"]["lucro_em_moeda"]},
            # OUTRA medida: só quantas unidades da moeda o robô tem a mais/menos (sem contar o USDT). Não é o ganho.
            "variacao_moeda": {"moeda": base, "valor": g.base_robo - g.base_total0},
            "moeda_inicial": g.base_total0, "moeda_do_robo": g.base_robo,
            # o ganho dividido em duas partes que SOMAM o ganho total: moeda a mais + USDT a mais (em moeda, ao preço atual)
            "partes": {"moeda": g.base_robo - g.base_total0, "usdt": g.quote_robo - g.quote_total0,
                       "usdt_em_moeda": (g.quote_robo - g.quote_total0) / preco},
            # ganho da operação atual = lucro já realizado nos ciclos fechados + o que ainda está em aberto (soma exata)
            "lucro_grade": (lg := lucro_da_grade(con, g, preco)),
            "pnl_flutuante": r["operacao_atual"]["lucro_em_moeda"] - lg,
            # o que vem de operações anteriores (já encerradas): lucro_grade + pnl_flutuante + anteriores = ganho total
            "ganho_anteriores": r["total"]["lucro_em_moeda"] - r["operacao_atual"]["lucro_em_moeda"],
            "pior_queda_pct": (Decimal(json.loads(q[0])[1]) * 100) if (q := con.execute(
                "SELECT valor FROM settings WHERE chave='queda'").fetchone()) else None,
            "ciclos": {"operacao_atual": r["operacao_atual"]["ciclos"], "total": r["total"]["ciclos"]},
            "taxas": {"por_moeda": taxas, "equivalente": _ref(taxas_usdt, brl)},
        }
    return painel
