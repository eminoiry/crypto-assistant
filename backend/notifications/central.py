"""Central de avisos: o motor grava eventos (tabela `events`); aqui eles são roteados por canal.
App = ler a tabela. Telegram = fila `telegram_estado`. Telegram fora do ar nunca afeta o app nem o robô."""
NIVEIS = ("critico", "importante", "informativo")
SEMPRE_TELEGRAM = {"alta_forte"}              # condição do usuário: este aviso sempre vai ao Telegram
COM_BOTAO_PAUSAR = {"alta_forte", "feed_sem_dados"}   # único botão permitido (gatilho D)
_ICONE = {"critico": "🔴", "importante": "🟠", "informativo": "🔹"}


def niveis_telegram(con, padrao: str = "critico,importante") -> set[str]:
    l = con.execute("SELECT valor FROM settings WHERE chave='telegram_niveis'").fetchone()
    return {n for n in (l[0] if l else padrao).split(",") if n in NIVEIS}


def definir_niveis_telegram(con, niveis: list[str]) -> None:
    if not set(niveis) <= set(NIVEIS):
        raise ValueError("nível inválido")
    con.execute("INSERT OR REPLACE INTO settings VALUES ('telegram_niveis', ?)", (",".join(niveis),))
    con.commit()


def rotear(con, padrao: str = "critico,importante") -> int:
    """Decide, para cada evento novo, se vai ao Telegram (nível escolhido pelo usuário ou tipo obrigatório)."""
    niveis = niveis_telegram(con, padrao)
    novos = con.execute("SELECT id, nivel, tipo FROM events WHERE telegram_estado IS NULL").fetchall()
    for e in novos:
        vai = e["nivel"] in niveis or e["tipo"] in SEMPRE_TELEGRAM
        con.execute("UPDATE events SET telegram_estado=? WHERE id=?", ("pendente" if vai else "ignorada", e["id"]))
    con.commit()
    return len(novos)


def formatar(e) -> str:
    """Mensagem curta em português: sem chaves, sem saldo detalhado."""
    return f"{_ICONE.get(e['nivel'], '')} {e['mensagem']}"[:350]


def listar(con, so_nao_lidas: bool = False, limite: int = 50) -> list[dict]:
    q = "SELECT id, tempo_ms, nivel, tipo, mensagem, lida, acao, acao_dados, acao_estado, operacao FROM events"
    if so_nao_lidas:
        q += " WHERE lida=0"
    linhas = [dict(r) for r in con.execute(q + " ORDER BY id DESC LIMIT ?", (limite,)).fetchall()]
    if len(linhas) == limite:   # o que ainda espera a sua resposta não some atrás dos avisos novos
        linhas += [dict(r) for r in con.execute(q.split(" WHERE")[0] + " WHERE acao_estado='pendente' AND id<? ORDER BY id DESC",
                                                (linhas[-1]["id"],)).fetchall()]
    return linhas


def marcar_todas_lidas(con, ate: int) -> None:
    """Só até o último aviso que a tela mostrou: o que chegar durante o clique continua não lido."""
    con.execute("UPDATE events SET lida=1 WHERE lida=0 AND id<=?", (ate,))
    con.commit()


def marcar_lida(con, evento_id: int) -> None:
    con.execute("UPDATE events SET lida=1 WHERE id=?", (evento_id,))
    con.commit()
