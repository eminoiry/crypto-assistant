"""Consumidor de comandos. O motor é o ÚNICO que altera o grid; app e Telegram só inserem linhas em `comandos`.
Roda por relógio (1-2 s), não por tique: com o feed fora do ar também precisa valer (ex.: Pausar)."""
import json
import time
from decimal import Decimal

from backend.exchange.base import ErroOrdem

EXIGEM_OPERACAO = {"decidir", "vender_mesmo_assim", "aprovar_sg", "recusar_sg", "parar_tudo", "cancelar_recompra"}
EXIGEM_DADOS_FRESCOS = {"decidir", "vender_mesmo_assim", "aprovar_sg"}   # usam o preço atual
TIPOS = {"pausar", "retomar", "aprovar_sg", "recusar_sg", "decidir", "vender_mesmo_assim",
         "iniciar", "parar_tudo", "converter_lucro", "cancelar_recompra"}
DO_ROBO = {"iniciar", "parar_tudo", "converter_lucro"}   # valem mesmo sem grade em andamento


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
    """Aplica os comandos pendentes. `alvo` é um Robô (pode estar sem grade) ou uma grade.
    Marca 'aplicado' na MESMA transação que salva o estado. Devolve quantos."""
    from backend.engine.robo import Robo
    robo = alvo if isinstance(alvo, Robo) else Robo(alvo.con, grid=alvo)
    con = robo.con
    pend = con.execute("SELECT * FROM comandos WHERE aplicado_ms IS NULL ORDER BY id").fetchall()
    if not pend:
        return 0
    resultados = []
    for c in pend:
        resultados.append((c["id"], _aplicar_robo(robo, c, preco)))
    agora = int(time.time() * 1000)
    marcar = lambda cn: cn.executemany("UPDATE comandos SET aplicado_ms=?, resultado=? WHERE id=?",
                                       [(agora, r, i) for i, r in resultados])
    if robo.grid:
        robo.grid.salvar(depois=marcar)
    else:
        with con:
            marcar(con)
    return len(pend)


def _aplicar_robo(robo, c, preco) -> str:
    t, dados = c["tipo"], json.loads(c["dados"] or "{}")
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
    except ErroOrdem as e:
        robo.evento("importante", "comando_falhou", f"'{t}' não pôde ser feito: {e}")
        return f"falhou: {e}"
    except Exception as e:   # noqa: BLE001 - bug nosso: marca como feito (não repete) e avisa
        robo.evento("critico", "erro_interno", f"Erro interno ao aplicar '{t}' ({type(e).__name__}).")
        return f"falhou: {type(e).__name__}"


def _aplicar(grid, c, preco: Decimal) -> str:
    dados = json.loads(c["dados"] or "{}")
    if c["operacao"] is not None and c["operacao"] != grid.operacao_id:
        grid._evento("informativo", "comando_rejeitado", f"'{c['tipo']}' era de uma operação antiga e foi ignorado.")
        return "rejeitado: operação antiga"
    if c["tipo"] in EXIGEM_DADOS_FRESCOS and not grid.dados_ok():
        grid._evento("importante", "comando_rejeitado", f"'{c['tipo']}' recusado: dados de mercado velhos. Tente de novo quando voltarem.")
        return "rejeitado: dados velhos"
    try:
        t = c["tipo"]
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
    except (ErroOrdem, KeyError) as e:
        grid._evento("importante", "comando_falhou", f"'{c['tipo']}' não pôde ser feito: {e}")
        return f"falhou: {e}"
    except Exception as e:   # noqa: BLE001 - bug nosso: marca como feito (não repete a cada 1,5 s) e avisa
        grid._evento("critico", "erro_interno", f"Erro interno ao aplicar '{c['tipo']}' ({type(e).__name__}).")
        return f"falhou: {type(e).__name__}"


def operacao_atual(con) -> int | None:
    """Número da operação em andamento (lido do estado salvo), para o Telegram carimbar o comando."""
    l = con.execute("SELECT dados_json FROM bot_state WHERE id=1").fetchone()
    return json.loads(l[0])["hist"]["operacoes"] if l else None
