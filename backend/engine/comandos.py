"""Consumidor de comandos. O motor é o ÚNICO que altera o grid; app e Telegram só inserem linhas em `comandos`.
Roda por relógio (1-2 s), não por tique: com o feed fora do ar também precisa valer (ex.: Pausar)."""
import json
import time
import traceback
from decimal import Decimal

from backend.strategies.grid_base import OPERANDO
from backend.exchange.base import ErroOrdem

EXIGEM_OPERACAO = {"decidir", "vender_mesmo_assim", "aprovar_sg", "recusar_sg", "parar_tudo", "cancelar_recompra"}
EXIGEM_DADOS_FRESCOS = {"decidir", "vender_mesmo_assim", "aprovar_sg"}   # usam o preço atual
TIPOS = {"pausar", "retomar", "aprovar_sg", "recusar_sg", "decidir", "vender_mesmo_assim",
         "iniciar", "parar_tudo", "converter_lucro", "cancelar_recompra"}
NAO_REPETIR = {"decidir", "vender_mesmo_assim"}   # podem vender ou comprar a mercado


def inserir(con, tipo: str, origem: str, dados: dict | None = None, evento_id: int | None = None, operacao: int | None = None) -> int:
    """Usado pela API e pelo Telegram (nunca mexem no grid direto)."""
    if tipo not in TIPOS:
        raise ValueError(f"comando desconhecido: {tipo}")
    if tipo in EXIGEM_OPERACAO and operacao is None:
        raise ValueError(f"o comando {tipo} precisa informar a operação")
    cur = con.execute("INSERT INTO comandos (tempo_ms, tipo, dados, origem, evento_id, operacao) VALUES (?,?,?,?,?,?)",
                      (int(time.time() * 1000), tipo, json.dumps(dados or {}), origem, evento_id, operacao))
    con.commit()
    return cur.lastrowid


def consumir(alvo, preco: Decimal | None = None) -> int:
    """Aplica os comandos pendentes, um por vez. `alvo` é um Robô (pode estar sem grade) ou uma grade.
    Marca 'aplicado' junto com o estado salvo. Se cair no meio, o comando volta para a fila (um "iniciar" repetido é
    recusado; "parar tudo" pode repetir), menos os de NAO_REPETIR. Devolve quantos."""
    from backend.engine.robo import Robo
    robo = alvo if isinstance(alvo, Robo) else Robo(alvo.con, grid=alvo)
    con = robo.con
    pend = con.execute("SELECT * FROM comandos WHERE aplicado_ms IS NULL ORDER BY id").fetchall()
    marcar = "UPDATE comandos SET aplicado_ms=?, resultado=? WHERE id=?"
    for c in pend:
        with robo.atomico():
            if c["tipo"] in NAO_REPETIR:     # marcado ANTES: uma queda no meio nunca vira uma segunda venda
                con.execute(marcar, (int(time.time() * 1000), "interrompido: confira o resultado antes de repetir", c["id"]))
                con.commit()
            r = _aplicar_robo(robo, c, preco)
            args = (int(time.time() * 1000), r, c["id"])
            if robo.grid:
                robo.grid.salvar(depois=lambda cn: cn.execute(marcar, args))
            else:
                with con:
                    con.execute(marcar, args)
    return len(pend)


def _aplicar_robo(robo, c, preco) -> str:
    t, dados = c["tipo"], json.loads(c["dados"] or "{}")
    antes = robo.grid.operacao_id if robo.grid else None
    try:
        if t == "iniciar":
            return robo.iniciar(dados)
        if t == "converter_lucro":
            return robo.converter_lucro(bool(dados.get("ligado")))
        if not robo.grid:
            return "rejeitado: nenhuma operação em andamento"
        if c["operacao"] is not None and c["operacao"] != robo.grid.operacao_id:
            robo.grid._evento("informativo", "comando_rejeitado", f"'{t}' era de uma operação antiga e foi ignorado.")
            return "rejeitado: operação antiga"
        if t == "parar_tudo":
            return robo.parar_tudo()
        if t == "cancelar_recompra":
            robo.grid.cancelar_recompra()
            return "ok"
        return _aplicar(robo.grid, c, preco if preco is not None else robo.preco_atual())
    except (ErroOrdem, KeyError) as e:       # recusa esperada
        (robo.grid._evento if robo.grid else robo.evento)("importante", "comando_falhou", f"'{t}' não pôde ser feito: {e}")
        return f"falhou: {e}"
    except Exception as e:   # noqa: BLE001 - bug nosso: volta ao estado salvo, marca como feito e avisa
        traceback.print_exception(e)
        robo.recarregar()
        g = robo.grid
        if t in ("iniciar", "decidir") and g and g.estado == OPERANDO and g.operacao_id != antes:     # o início ficou salvo
            robo.evento("critico", "erro_interno", f"Erro interno durante o início ({type(e).__name__}), mas a operação começou e está salva. Confira as ordens.")
            return "ok"
        robo.evento("critico", "erro_interno", f"Erro interno ao aplicar '{t}' ({type(e).__name__}). Confira o resultado.")
        return f"falhou: {type(e).__name__}"


def _aplicar(grid, c, preco: Decimal) -> str:
    t, dados = c["tipo"], json.loads(c["dados"] or "{}")
    if t in EXIGEM_DADOS_FRESCOS and not grid.dados_ok():
        grid._evento("importante", "comando_rejeitado", f"'{t}' recusado: dados de mercado velhos. Tente de novo quando voltarem.")
        return "rejeitado: dados velhos"
    if t == "pausar":
        grid.pausar()
    elif t == "retomar":
        grid.retomar_criacao()
    elif t in ("aprovar_sg", "recusar_sg"):
        if not hasattr(grid, "responder_proposta"):
            return "rejeitado: esta estratégia não tem proposta de SG"
        return grid.responder_proposta(c["evento_id"], t == "aprovar_sg", c["operacao"], preco)
    elif t == "decidir":
        grid.decidir(dados["opcao"], preco, confirmado=True)
    elif t == "vender_mesmo_assim":
        grid.vender_mesmo_assim(confirmado=True)
    return "ok"


def operacao_atual(con) -> int | None:
    """Número da operação em andamento (lido do estado salvo), para o Telegram carimbar o comando."""
    l = con.execute("SELECT dados_json FROM bot_state WHERE id=1").fetchone()
    return json.loads(l[0])["hist"]["operacoes"] if l else None
