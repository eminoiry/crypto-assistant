"""Leitura constante de velas: histórico por REST + tempo real por WebSocket com reconexão.
Se os dados ficarem velhos, `atualizado()` devolve False e o robô deve parar de criar ordens (plano 10.6)."""
import asyncio
import json
import ssl
import time
import traceback

import certifi
import httpx
import websockets

from backend.db import database
from backend.market import candles

REST = "https://api.binance.com/api/v3/klines"
WS = "wss://stream.binance.com:9443/stream?streams="


def baixar_periodo(simbolo: str, intervalo: str, inicio_ms: int, fim_ms: int, cliente=httpx) -> list[candles.Vela]:
    """Histórico longo: pede em blocos de 1000 velas (limite da Binance) entre duas datas."""
    todas, cursor = [], inicio_ms
    while cursor < fim_ms:
        r = cliente.get(REST, params={"symbol": simbolo, "interval": intervalo, "startTime": cursor,
                                      "endTime": fim_ms, "limit": 1000}, timeout=20)
        r.raise_for_status()
        linhas = r.json()
        if not linhas:
            break
        todas += [candles.de_rest(simbolo, intervalo, l) for l in linhas]
        cursor = int(linhas[-1][6]) + 1   # logo depois do fechamento da última
    return todas


def _conectar_padrao(url):
    # Certificados do certifi (o Python do macOS nem sempre confia nos do sistema); a verificação continua LIGADA.
    return websockets.connect(url, ssl=ssl.create_default_context(cafile=certifi.where()))


def baixar_historico(simbolo: str, intervalo: str, limite: int = 500, cliente=httpx, url: str = REST) -> list[candles.Vela]:
    r = cliente.get(url, params={"symbol": simbolo, "interval": intervalo, "limit": limite}, timeout=15)
    r.raise_for_status()
    return [candles.de_rest(simbolo, intervalo, linha) for linha in r.json()]


GUARDA_1M_MS = 30 * 24 * 3600 * 1000


def sincronizar(caminho_db: str, simbolos, intervalos, limite: int = 500, baixar=baixar_historico) -> None:
    """Baixa o histórico recente e grava no banco. Roda na partida e a cada reconexão (tapa buracos).
    Abre conexão própria porque roda em outra thread (SQLite não divide conexão entre threads)."""
    con = database.conectar(caminho_db)
    try:
        for s in simbolos:
            for i in intervalos:
                candles.salvar(con, baixar(s, i, limite))
            # 1 min: ~525 mil linhas por ano se nada apagar. Guarda 30 dias, contados da vela mais nova (não do relógio).
            con.execute("DELETE FROM candles WHERE simbolo=? AND intervalo='1m' AND abertura_ms < "
                        "(SELECT MAX(abertura_ms) FROM candles WHERE simbolo=? AND intervalo='1m') - ?", (s, s, GUARDA_1M_MS))
        con.commit()
    finally:
        con.close()


class Gravador:
    """Callback do Feed: grava cada vela ao vivo no banco (conexão aberta na thread que o usa)."""
    def __init__(self, caminho_db: str):
        self.caminho_db, self._con = caminho_db, None

    def __call__(self, vela: candles.Vela) -> None:
        if self._con is None:
            self._con = database.conectar(self.caminho_db)
        candles.salvar(self._con, [vela])


def url_stream(simbolos: list[str], intervalos: list[str], base: str = WS) -> str:
    return base + "/".join(f"{s.lower()}@kline_{i}" for s in simbolos for i in intervalos)


class Feed:
    def __init__(self, simbolos, intervalos, ao_receber, conectar=_conectar_padrao, max_idade_s=90, ao_conectar=None, ao_sincronizado=None, ws=WS):
        self.simbolos, self.intervalos, self.ws = simbolos, intervalos, ws
        self.ao_receber = ao_receber          # função chamada com cada Vela
        self.ao_conectar = ao_conectar        # chamado a cada conexão bem-sucedida (ex.: preencher buracos)
        self.ao_sincronizado = ao_sincronizado  # roda na thread do loop, depois do preenchimento do histórico
        self._conectar = conectar             # injetável para teste
        self.max_idade_s = max_idade_s
        self.ultima_msg = 0.0                 # relógio monotônico da última mensagem
        self.reconexoes = 0
        self.ultimo_erro: Exception | None = None         # erro de rede/conexão
        self.ultimo_erro_callback: Exception | None = None  # erro no nosso código (não derruba a conexão)

    def atualizado(self) -> bool:
        return time.monotonic() - self.ultima_msg < self.max_idade_s

    async def rodar(self, espera_max_s: float = 30):
        """Roda para sempre; ao cair, espera (1s, 2s, 4s... até o máximo) e reconecta."""
        espera = 1.0
        url = url_stream(self.simbolos, self.intervalos, self.ws)
        while True:
            try:
                async with self._conectar(url) as ws:
                    espera = 1.0
                    self.ultimo_erro = None
                    if self.ao_conectar:
                        await asyncio.to_thread(self.ao_conectar)
                        self.ultima_msg = time.monotonic()   # o histórico veio agora do REST: dados frescos
                    if self.ao_sincronizado:
                        try:
                            self.ao_sincronizado()
                        except Exception as e:   # bug nosso, não queda de rede
                            traceback.print_exception(e)
                            self.ultimo_erro_callback = e
                    async for texto in ws:
                        self.ultima_msg = time.monotonic()
                        vela = candles.de_websocket(json.loads(texto))
                        if vela:
                            try:
                                self.ao_receber(vela)
                            except Exception as e:  # bug nosso não é queda de rede: não reconecta
                                traceback.print_exception(e)
                                self.ultimo_erro_callback = e
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.ultimo_erro = e  # queda de rede: tenta de novo (o aviso ao usuário vem das notificações, fase 5)
            self.reconexoes += 1
            await asyncio.sleep(espera)
            espera = min(espera * 2, espera_max_s)
