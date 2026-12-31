"""Canal Telegram via API HTTP do bot (httpx; sem biblioteca nova). Regras (plano 7 e 10.8):
- só o chat autorizado é atendido (qualquer outro é ignorado, sem resposta);
- o token NUNCA é registrado: erros guardam só o TIPO da exceção (a URL das chamadas contém o token);
- falha do Telegram nunca derruba o robô: tudo é capturado e marcado na fila.
Único botão: "Pausar robô", com confirmação de uso único que expira em 5 minutos (gatilho D)."""
import asyncio
import datetime
import json
import logging
import secrets
import time

import httpx

from backend.analysis.cenario import FUSO
from backend.engine import comandos
from backend.notifications import central

MAX_TENTATIVAS = 5                 # só erros HTTP "de verdade" contam (queda de rede não conta)
DESISTIR_APOS_MS = 24 * 3600 * 1000
ATRASO_MS = 2 * 60 * 1000
# O httpx registra a URL inteira (com o token) em INFO: silencia para nunca vazar o token em log.
for _nome in ("httpx", "httpcore"):
    logging.getLogger(_nome).setLevel(logging.WARNING)
VALIDADE_NONCE_MS = 5 * 60 * 1000
TEXTO_CONFIRMA = ("Pausar o robô? As ordens abertas serão canceladas (nada é comprado nem vendido) e voltam "
                  "quando você retomar no app. O Stop-Loss continua valendo.")


class Telegram:
    def __init__(self, token: str, chat_id: str, cliente: httpx.AsyncClient | None = None, espera_base: float = 5.0):
        self._token, self.chat_id = token, str(chat_id)
        self.espera_base, self._espera, self._pausado_ate = espera_base, 0.0, 0.0
        self._cliente = cliente or httpx.AsyncClient(timeout=httpx.Timeout(10, read=35))
        self.ultimo_erro: str | None = None     # só o nome do tipo da exceção

    async def _chamar_tipo(self, metodo: str, **corpo):
        """Devolve (tipo, resultado, retry_after). tipo: ok | rede | limite | http. Nunca propaga nem guarda o texto do erro."""
        try:
            r = await self._cliente.post(f"https://api.telegram.org/bot{self._token}/{metodo}", json=corpo)
        except Exception as e:                  # noqa: BLE001 - erro de rede/timeout: só o nome do tipo
            self.ultimo_erro = type(e).__name__
            return "rede", None, 0
        if r.status_code == 429:
            try:
                espera = int(r.json().get("parameters", {}).get("retry_after", 30))
            except Exception:                   # noqa: BLE001
                espera = 30
            self.ultimo_erro = "HTTP429"
            return "limite", None, espera
        if r.status_code >= 400:
            self.ultimo_erro = f"HTTP{r.status_code}"
            return "http", None, 0
        try:
            return "ok", r.json().get("result"), 0
        except Exception:                       # noqa: BLE001
            return "http", None, 0

    async def _chamar(self, metodo: str, **corpo):
        tipo, res, _ = await self._chamar_tipo(metodo, **corpo)
        return res if tipo == "ok" else None

    # ---------- saída ----------
    async def enviar(self, texto: str) -> None:
        """Mensagem solta, fora da fila de avisos: se a rede falhar, perde-se (a próxima vem depois)."""
        await self._chamar("sendMessage", chat_id=self.chat_id, text=texto)

    async def enviar_pendentes(self, con) -> int:
        """Envia a fila. Queda de rede NÃO gasta tentativa: espera com backoff (até 5 min) e tenta de novo.
        Só desiste de um aviso depois de 24 h ou de 5 erros HTTP (bot bloqueado, chat errado)."""
        agora_ms = int(time.time() * 1000)
        con.execute("UPDATE events SET telegram_estado='falhou' WHERE telegram_estado='pendente' AND tempo_ms < ?",
                    (agora_ms - DESISTIR_APOS_MS,))
        con.commit()                                   # nunca deixar gravação aberta durante a espera (trancava o banco)
        if time.monotonic() < self._pausado_ate:
            return 0
        enviados = 0
        for e in con.execute("SELECT * FROM events WHERE telegram_estado='pendente' ORDER BY id LIMIT 10").fetchall():
            texto = central.formatar(e)
            if agora_ms - e["tempo_ms"] > ATRASO_MS:      # saiu atrasado: mostra a hora em que aconteceu
                texto = f"[{datetime.datetime.fromtimestamp(e['tempo_ms'] / 1000, FUSO):%H:%M}] " + texto
            corpo = {"chat_id": self.chat_id, "text": texto}
            if e["tipo"] in central.COM_BOTAO_PAUSAR:
                corpo["reply_markup"] = {"inline_keyboard": [[{"text": "⏸ Pausar robô", "callback_data": "pausar"}]]}
            tipo, _, espera = await self._chamar_tipo("sendMessage", **corpo)
            if tipo == "ok":
                con.execute("UPDATE events SET telegram_estado='enviada' WHERE id=?", (e["id"],))
                self._espera, enviados = 0.0, enviados + 1
            elif tipo == "rede":
                self._espera = min(max(self._espera * 2, self.espera_base), 300.0)
                self._pausado_ate = time.monotonic() + self._espera
                con.commit()
                break                                   # o resto da fila espera a rede voltar
            elif tipo == "limite":
                self._pausado_ate = time.monotonic() + espera
                con.commit()
                break
            else:
                tent = e["tentativas"] + 1
                con.execute("UPDATE events SET tentativas=?, telegram_estado=? WHERE id=?",
                            (tent, "falhou" if tent >= MAX_TENTATIVAS else "pendente", e["id"]))
            con.commit()
        return enviados

    # ---------- entrada (botão) ----------
    async def processar_update(self, con, u: dict) -> None:
        cb = u.get("callback_query")
        if not cb:
            return
        chat = str(((cb.get("message") or {}).get("chat") or {}).get("id", ""))
        if str(cb.get("from", {}).get("id", "")) != self.chat_id or chat != self.chat_id:
            return                               # não autorizado: ignora sem responder
        dado, agora = cb.get("data", ""), int(time.time() * 1000)
        if dado == "pausar":
            nonce = secrets.token_hex(4)
            con.execute("INSERT OR REPLACE INTO settings VALUES ('tg_nonce', ?)", (f"{nonce}|{agora + VALIDADE_NONCE_MS}",))
            con.commit()
            await self._chamar("answerCallbackQuery", callback_query_id=cb["id"])
            await self._chamar("sendMessage", chat_id=self.chat_id, text=TEXTO_CONFIRMA, reply_markup={"inline_keyboard": [[
                {"text": "Sim, pausar", "callback_data": f"ok:{nonce}"},
                {"text": "Cancelar", "callback_data": f"no:{nonce}"}]]})
            return
        acao, _, nonce = dado.partition(":")
        l = con.execute("SELECT valor FROM settings WHERE chave='tg_nonce'").fetchone()
        valido = bool(l) and l[0].split("|")[0] == nonce and int(l[0].split("|")[1]) > agora
        if acao in ("ok", "no") and valido:
            con.execute("DELETE FROM settings WHERE chave='tg_nonce'")   # uso único
            con.commit()
            if acao == "ok":
                comandos.inserir(con, "pausar", "telegram", operacao=comandos.operacao_atual(con))
            await self._chamar("answerCallbackQuery", callback_query_id=cb["id"],
                               text="Pausando…" if acao == "ok" else "Cancelado")
        elif acao in ("ok", "no"):
            await self._chamar("answerCallbackQuery", callback_query_id=cb["id"], text="Pedido expirado. Toque em Pausar de novo.")

    async def polling(self, con, pausa_s: float = 1.0):
        """Long polling (getUpdates). Guarda o offset no banco para não repetir toques depois de reiniciar."""
        while True:
            l = con.execute("SELECT valor FROM settings WHERE chave='telegram_offset'").fetchone()
            ups = await self._chamar("getUpdates", offset=int(l[0]) if l else 0, timeout=25,
                                     allowed_updates=["callback_query"])
            for u in ups or []:
                try:
                    await self.processar_update(con, u)
                except Exception as e:           # noqa: BLE001
                    self.ultimo_erro = type(e).__name__
                con.execute("INSERT OR REPLACE INTO settings VALUES ('telegram_offset', ?)", (str(u["update_id"] + 1),))
                con.commit()
            await asyncio.sleep(pausa_s if ups is None else 0.05)
