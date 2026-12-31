"""Calendário econômico: eventos de alto impacto dos EUA (Fed, inflação, emprego).
Fonte principal: exportação semanal do Forex Factory. Se falhar, lista fixa com as reuniões do Fed.
O conteúdo é de fora: tamanho limitado, só data e título curto."""
import asyncio
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

# Só existe a semana atual (a "nextweek" respondia 404 em 22/12/2026).
URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FIXO = Path(__file__).with_name("calendario_fixo.json")
VALIDADE_MS = 12 * 3600 * 1000            # o site bloqueia quem pede demais
NOVA_TENTATIVA_MS = 3600 * 1000           # depois de uma falha
JANELA_MS = 48 * 3600 * 1000
MAX_BYTES = 1_000_000


def ler(corpo: bytes) -> list[dict]:
    if len(corpo) > MAX_BYTES:
        raise ValueError("calendário grande demais")
    eventos = []
    for e in json.loads(corpo):
        if e.get("country") != "USD" or e.get("impact") != "High":
            continue
        try:
            quando = dt.datetime.fromisoformat(e["date"])
        except (KeyError, TypeError, ValueError):
            continue
        titulo = " ".join(str(e.get("title", "")).split())[:80]
        if titulo and quando.tzinfo:
            eventos.append({"titulo": titulo, "tempo_ms": int(quando.timestamp() * 1000)})
    return eventos


def fixos() -> list[dict]:
    f = json.loads(FIXO.read_text(encoding="utf-8"))
    fuso, hora = ZoneInfo(f["fuso"]), dt.time.fromisoformat(f["hora"])
    return [{"titulo": f["titulo"], "tempo_ms": int(dt.datetime.combine(dt.date.fromisoformat(d), hora, fuso).timestamp() * 1000)}
            for d in f["datas"]]


def baixar(cliente=httpx) -> list[dict]:
    r = cliente.get(URL, headers={"User-Agent": "LeitorDeNoticias/0.1"}, timeout=15, follow_redirects=True)
    r.raise_for_status()
    return ler(r.content)


async def proximos(con, agora_ms: int, baixar=baixar) -> tuple[str, list[dict]]:
    """(fonte, eventos das próximas 48 h). O cache fica em settings; o banco só é tocado no loop principal."""
    l = con.execute("SELECT valor FROM settings WHERE chave='calendario_cache'").fetchone()
    c = json.loads(l[0]) if l else {"tentado_ms": 0, "ok": False, "eventos": []}
    if agora_ms - c["tentado_ms"] >= (VALIDADE_MS if c["ok"] else NOVA_TENTATIVA_MS):
        try:
            c.update(eventos=await asyncio.to_thread(baixar), ok=True)
        except Exception:        # noqa: BLE001 - fora do ar ou formato mudou: vale a lista fixa
            c["ok"] = False
        c["tentado_ms"] = agora_ms
        con.execute("INSERT OR REPLACE INTO settings VALUES ('calendario_cache', ?)", (json.dumps(c, ensure_ascii=False),))
        con.commit()
    eventos = list(c["eventos"])
    if not c["ok"]:              # o que já estava salvo continua valendo, somado às datas do Fed
        horas = {e["tempo_ms"] for e in eventos}
        eventos += [e for e in fixos() if e["tempo_ms"] not in horas]
    janela = sorted((e for e in eventos if agora_ms <= e["tempo_ms"] <= agora_ms + JANELA_MS), key=lambda e: e["tempo_ms"])
    return ("Forex Factory" if c["ok"] else "lista fixa"), janela[:8]
