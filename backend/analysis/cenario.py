"""Relatório de cenários (Fase 9): velas + manchetes + IA (ou regras, se a IA faltar).
A rede roda numa thread; o banco e o robô só são tocados no loop principal."""
import asyncio
import datetime as dt
import json
import time
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import httpx

from backend.analysis import correlacao, ia
from backend.market import feed, indicators
from backend.news import calendario, coleta
from backend.strategies.grid_base import OPERANDO

PROVEDORES = ("gemini", "nenhum")
INTERVALO_MS = 4 * 3600 * 1000            # escolhido pelo usuário: a cada 4 horas
NOVA_TENTATIVA_MS = 15 * 60 * 1000        # quando a IA falhou
HORA_RESUMO = 8                           # primeiro relatório depois das 8h vai ao Telegram
FUSO = ZoneInfo("America/Sao_Paulo")
ESPERA_PROPOSTA_MS = 24 * 3600 * 1000     # não repete a proposta de subir o SG no mesmo dia


def _agora() -> int:
    return int(time.time() * 1000)


def ajuste(con, chave: str, padrao: str) -> str:
    l = con.execute("SELECT valor FROM settings WHERE chave=?", (chave,)).fetchone()
    return l[0] if l else padrao


def gravar_ajuste(con, chave: str, valor: str) -> None:
    con.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (chave, valor))


def provedor_escolhido(con) -> str:
    p = ajuste(con, "ia_provedor", "nenhum")
    return p if p in PROVEDORES else "nenhum"      # banco antigo pode ter "anthropic" (removido, D-038)


def ultimo(con) -> dict | None:
    l = con.execute("SELECT conteudo FROM cenarios ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(l[0]) if l else None


def _num(x) -> str:
    return f"{x:,.0f}".replace(",", ".")


def _pct(a, b) -> str:
    return f"{(a - b) / b * 100:+.1f}".replace(".", ",") + "%"


def mercado(baixar=feed.baixar_historico) -> dict:
    """Números das velas de 4h (tendência) usados pela IA e pelas regras. Levanta exceção sem internet."""
    velas = baixar("BTCUSDT", "4h", 200)
    f = [v.fechamento for v in velas]
    preco = f[-1]
    sup, res = indicators.suporte_resistencia(velas, preco)
    m20, m50, r = indicators.media_movel(f, 20), indicators.media_movel(f, 50), indicators.rsi(f)
    if m20 is None or m50 is None:
        raise ValueError("poucas velas")
    vies = "alta" if preco > m20 > m50 else "baixa" if preco < m20 < m50 else "lateral"
    return {"preco": preco, "var_24h": _pct(preco, f[-7]), "var_7d": _pct(preco, f[-43] if len(f) >= 43 else f[0]),
            "media_20": m20, "media_50": m50, "rsi": r, "suporte": sup, "resistencia": res, "vies": vies}


def comparar_eth(baixar=feed.baixar_historico) -> dict | None:
    """BTC x ETH. Se falhar, o relatório sai sem a comparação (não derruba o resto)."""
    try:
        return correlacao.calcular(baixar("BTCUSDT", "4h", 600), baixar("ETHUSDT", "4h", 600))
    except (httpx.HTTPError, ValueError):
        return None


def _data(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, FUSO).strftime("%d/%m %H:%M")


def por_regras(m: dict, eventos: list = ()) -> dict:
    nome = {"alta": "em alta", "baixa": "em queda", "lateral": "de lado"}[m["vies"]]
    sup, res = m["suporte"], m["resistencia"]
    cenarios = [
        {"se": f"o preço passar de {_num(res)}" if res else "o preço fizer uma nova máxima",
         "entao": "a alta ganha força; as vendas da grade tendem a executar."},
        {"se": f"o preço perder {_num(sup)}" if sup else "o preço fizer uma nova mínima",
         "entao": "a queda pode continuar; confira se o Stop-Loss está onde você quer."},
    ]
    alerta = (f"Atenção: {eventos[0]['titulo'][:40]} em {_data(eventos[0]['tempo_ms'])}; o preço pode oscilar." if eventos
              else "Cenários calculados só pelas velas, sem leitura das notícias.")
    return {"resumo": [f"Bitcoin {nome} em US$ {_num(m['preco'])}.",
                       f"Em 24 h: {m['var_24h']}. Em 7 dias: {m['var_7d']}.",
                       alerta],
            "vies": m["vies"], "estrategia": "spqvj" if m["vies"] == "alta" else "conservador",
            "porque_estrategia": "Alta consistente combina com SPQVJ." if m["vies"] == "alta"
            else "Sem alta firme, o Conservador protege melhor.",
            "cenarios": cenarios}


def montar_pergunta(m: dict, noticias: list, macro: list, agora_ms: int, eventos: list = (),
                    corr: dict | None = None) -> str:
    data = _data

    def lista(itens):
        return "\n".join(f"- [{data(n['tempo_ms'])}] {n['titulo']}" for n in itens) or "(nenhuma relevante)"
    numeros = {k: round(float(v), 2) if isinstance(v, D) else v for k, v in m.items()}
    for k in ("preco", "media_20", "media_50", "suporte", "resistencia"):
        if m.get(k) is not None:
            numeros[k] = f"US$ {_num(m[k])}"   # a IA copia o preço como recebe
    return (f"Agora: {data(agora_ms)} (Brasília). Dê mais peso às manchetes recentes.\nDados do mercado (velas de 4 h):\n"
            f"{json.dumps(numeros, ensure_ascii=False)}\n\nManchetes de cripto:\n{lista(noticias)}\n\nEconomia:\n{lista(macro)}"
            + (f"\n\nBitcoin x Ethereum (correlação por janela; razão = 1 ETH em BTC):\n{json.dumps(corr)}" if corr else "") +
            f"\n\nAgenda dos EUA nas próximas 48 h, alto impacto (horário de Brasília):\n{lista(eventos)}"
            + ("\nUma das frases do resumo deve avisar do próximo evento da agenda, em português, com dia e hora, "
               "e dizer que o preço pode oscilar forte. Cruze esse horário com as velas e as notícias." if eventos else ""))


def montar(provedor: str, cfg, agora_ms: int, baixar=feed.baixar_historico, cliente_rss=None, chamar_ia=None,
           agenda=("", [])) -> dict:
    """Só rede e contas; não toca no banco (roda fora do loop)."""
    m = mercado(baixar)
    rss = {"cliente": cliente_rss} if cliente_rss else {}
    fonte, noticias = coleta.coletar(agora_ms, **rss)
    macro = coleta.coletar_macro(agora_ms, **rss)
    corr = comparar_eth(baixar)
    analise, aviso, autor = None, None, "regras"
    fonte_cal, eventos = agenda
    if provedor != "nenhum":
        pergunta = montar_pergunta(m, noticias, macro, agora_ms, eventos, corr)
        try:
            if chamar_ia:
                analise = chamar_ia(provedor, pergunta)
            else:
                analise = ia.gemini(pergunta, cfg.gemini_key, cfg.gemini_model)
            autor = provedor
        except ia.FalhaIA as e:
            aviso = str(e)
    explicacoes = (analise or {}).pop("agenda", [])
    if len(explicacoes) == len(eventos):      # contagem errada: melhor sem explicação do que trocada
        eventos = [{**e, "explicacao": x} for e, x in zip(eventos, explicacoes)]
    return {**(analise or por_regras(m, eventos)), "correlacao": corr, "eventos": eventos, "fonte_calendario": fonte_cal, "gerado_ms": agora_ms, "autor": autor, "provedor_pedido": provedor,
            "aviso_ia": aviso, "fonte": fonte, "noticias": noticias, "macro": macro, "preco": str(m["preco"])}


def precisa_gerar(con, provedor: str, agora_ms: int, partida: bool = False) -> bool:
    u = ultimo(con)
    if u is None or u["provedor_pedido"] != provedor:
        return True
    idade = agora_ms - u["gerado_ms"]
    if u.get("aviso_ia"):                     # IA falhou: tenta logo ao religar e depois a cada 15 min
        return partida or idade >= NOVA_TENTATIVA_MS
    return idade >= INTERVALO_MS


def salvar(con, rel: dict) -> None:
    con.execute("INSERT INTO cenarios (gerado_ms, conteudo) VALUES (?,?)", (rel["gerado_ms"], json.dumps(rel, ensure_ascii=False)))
    con.execute("DELETE FROM cenarios WHERE gerado_ms < ?", (rel["gerado_ms"] - 30 * 24 * 3600 * 1000,))
    con.commit()


def resumo_diario(con, agora_ms: int) -> bool:
    """Uma vez por dia (horário de Brasília), manda as 3 linhas como aviso; vai ao Telegram se o usuário quiser."""
    hoje = dt.datetime.fromtimestamp(agora_ms / 1000, FUSO)
    u = ultimo(con)
    if hoje.hour < HORA_RESUMO or not u or agora_ms - u["gerado_ms"] >= INTERVALO_MS:
        return False
    if ajuste(con, "cenario_enviado_dia", "") == hoje.date().isoformat():
        return False
    texto = "Cenário do dia: " + " ".join(u["resumo"])
    estado = "pendente" if ajuste(con, "cenario_telegram", "1") == "1" else "ignorada"
    con.execute("INSERT INTO events (tempo_ms, nivel, tipo, mensagem, telegram_estado) VALUES (?,?,?,?,?)",
                (agora_ms, "informativo", "resumo_cenario", texto[:340], estado))
    gravar_ajuste(con, "cenario_enviado_dia", hoje.date().isoformat())
    con.commit()
    return True


def propor_sg(robo, rel: dict) -> bool:
    """Gatilho da subida do Stop-Gain (só Agressivo): a IA vê alta, o Ethereum confirma (ver
    `correlacao.confirma_alta`), o preço está acima do início e não houve proposta nas últimas 24 h.
    Só PROPÕE; subir depende da aprovação no app."""
    g = robo.grid
    if not g or g.estrategia != "agressivo" or g.estado != OPERANDO or g.pausado or g.proposta_sg:
        return False
    if rel["autor"] == "regras" or rel["vies"] != "alta" or not correlacao.confirma_alta(rel.get("correlacao")):
        return False
    preco = robo.preco_atual()
    if preco is None or preco <= g.p0:
        return False
    if robo.con.execute("SELECT 1 FROM events WHERE tipo='proposta_sg' AND operacao=? AND tempo_ms > ?",
                        (g.operacao_id, rel["gerado_ms"] - ESPERA_PROPOSTA_MS)).fetchone():
        return False
    if g.propor_subida_sg("as notícias, o gráfico e a comparação com o Ethereum apontam alta") is None:
        return False
    g.salvar()
    robo.con.commit()
    return True


async def ciclo(robo, cfg, **injetar) -> None:
    """Chamado a cada poucos segundos: atende na hora o pedido do botão; o prazo automático é visto de minuto em minuto."""
    con, agora_ms = robo.con, _agora()
    pedido = ajuste(con, "cenario_pedido", "0") != "0"
    if not pedido and agora_ms - getattr(robo, "cenario_olhado_ms", 0) < 60_000:
        return
    robo.cenario_olhado_ms = agora_ms
    if pedido:                                # baixa o pedido antes: falha não vira repetição sem fim
        gravar_ajuste(con, "cenario_pedido", "0")
        con.commit()
    provedor = provedor_escolhido(con)
    partida = not getattr(robo, "cenario_visto", False)
    if pedido or precisa_gerar(con, provedor, agora_ms, partida):
        baixar_cal = injetar.pop("baixar_calendario", calendario.baixar)
        agenda = await calendario.proximos(con, agora_ms, baixar_cal)
        try:
            rel = await asyncio.to_thread(montar, provedor, cfg, agora_ms, agenda=agenda, **injetar)
        except httpx.HTTPError:               # sem internet: tenta no próximo minuto, sem alarme
            return
        ant = ultimo(con)
        if not rel["noticias"] and ant:       # fonte fora do ar: ficam as manchetes anteriores
            rel.update(fonte=ant["fonte"], noticias=ant["noticias"], noticias_ms=ant.get("noticias_ms", ant["gerado_ms"]))
        salvar(con, rel)
        propor_sg(robo, rel)
    robo.cenario_visto = True
    resumo_diario(con, _agora())
