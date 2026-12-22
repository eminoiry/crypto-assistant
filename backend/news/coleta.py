"""Coleta de manchetes por RSS. Só título, link e data (nunca o corpo da notícia).
O conteúdo é de fora: tamanho limitado, sem DOCTYPE e só links http(s)."""
import datetime as dt
import email.utils
import re
import xml.etree.ElementTree as ET

import httpx

from backend.news.sources import cointelegraph, investing

FONTES = (investing, cointelegraph)          # ordem de tentativa
MAX_BYTES = 2_000_000
MAX_ITENS = 12
IDADE_MAX_MS = 3 * 24 * 3600 * 1000
NAVEGADOR = {"User-Agent": "LeitorDeNoticias/0.1"}   # identifica o programa, sem dado pessoal


def _quando_ms(texto: str) -> int | None:
    try:
        d = dt.datetime.fromisoformat(texto.strip())
    except ValueError:
        try:
            d = email.utils.parsedate_to_datetime(texto.strip())
        except (TypeError, ValueError):
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp() * 1000)


def ler_rss(xml: bytes, agora_ms: int, max_itens: int = MAX_ITENS) -> list[dict]:
    if len(xml) > MAX_BYTES or b"<!DOCTYPE" in xml:
        raise ValueError("RSS recusado")
    itens = []
    for item in ET.fromstring(xml).iter("item"):
        titulo = " ".join((item.findtext("title") or "").split())[:200]
        link = (item.findtext("link") or "").strip()
        quando = _quando_ms(item.findtext("pubDate") or "")
        if not titulo or not link.startswith(("https://", "http://")) or quando is None:
            continue
        if agora_ms - quando <= IDADE_MAX_MS:
            itens.append({"titulo": titulo, "link": link, "tempo_ms": min(quando, agora_ms)})
    return sorted(itens, key=lambda i: -i["tempo_ms"])[:max_itens]


# Da economia geral só interessa o que costuma mexer com o Bitcoin.
ASSUNTO_MACRO = re.compile(r"\b(Fed|FOMC|CPI|PCE|payroll|Powell|Treasur\w*|ETF\w*)\b|(juro|inflação|emprego).*\b(EUA|americano)|\b(EUA|americano).*(juro|inflação|emprego)", re.I)
MAX_MACRO = 6


def coletar_macro(agora_ms: int, cliente=httpx) -> list[dict]:
    achadas = {}
    for url in investing.MACRO:
        try:
            r = cliente.get(url, headers=NAVEGADOR, timeout=15, follow_redirects=True)
            r.raise_for_status()
            for i in ler_rss(r.content, agora_ms, 200):
                if ASSUNTO_MACRO.search(i["titulo"]):
                    achadas[i["link"]] = i
        except Exception:        # noqa: BLE001 - sem macro o relatório continua
            continue
    return sorted(achadas.values(), key=lambda i: -i["tempo_ms"])[:MAX_MACRO]


def coletar(agora_ms: int, cliente=httpx) -> tuple[str | None, list[dict]]:
    """(nome da fonte, manchetes). (None, []) se todas falharem ou só tiverem notícia velha."""
    for fonte in FONTES:
        try:
            r = cliente.get(fonte.URL, headers=NAVEGADOR, timeout=15, follow_redirects=True)
            r.raise_for_status()
            itens = ler_rss(r.content, agora_ms)
        except Exception:        # noqa: BLE001 - fonte fora do ar ou formato mudou: tenta a próxima
            continue
        if itens:
            return fonte.NOME, itens
    return None, []
