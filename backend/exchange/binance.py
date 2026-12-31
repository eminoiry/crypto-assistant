"""Binance Spot **Testnet** (dinheiro fictício). O endereço é fixo aqui de propósito: não há caminho para a conta real.

O motor continua o mesmo do paper: `definir_preco()` devolve as execuções que já chegaram. Quem as busca é
`buscar()` (só rede, pode rodar em outra thread) seguido de `aplicar()` (no laço do robô).
Regra de ouro: na dúvida sobre uma ordem, não repete; consulta, e se não bater, pausa e avisa (`problemas`)."""
import hashlib
import hmac
import itertools
import json
import time
from dataclasses import asdict
from decimal import Decimal as D
from urllib.parse import urlencode

import httpx

from backend.exchange.base import ErroOrdem, Exchange, Execucao, Ordem, RegrasPar, SemResposta

REST = "https://testnet.binance.vision"
REST_VELAS = REST + "/api/v3/klines"
WS = "wss://stream.testnet.binance.vision/stream?streams="
PREFIXO = "ca-"                      # identifica as ordens deste robô
ABERTAS = ("ABERTA", "PARCIAL")
FRESCO_S = 30
PRAZO_INCERTO_MS = 15_000    # recvWindow (10 s) + folga: antes disso o pedido sem resposta ainda pode chegar
CURTO_S = 2.5                # pedidos feitos dentro do laço do robô


class Incerto(SemResposta):
    """Sem resposta: a Binance pode ou não ter feito o que foi pedido."""


class Recusa(ErroOrdem):
    def __init__(self, codigo, msg):
        super().__init__(f"Binance {codigo}: {msg}")
        self.codigo = codigo


class Limite(Recusa):
    """429/418: a Binance barrou o pedido (nada foi feito) e diz quanto esperar."""
    def __init__(self, status: int, espera: int):
        super().__init__(-1003, f"pedidos demais (HTTP {status}); espere {espera} s")
        self.espera = espera


class Api:
    """Pedidos assinados. Os erros nunca levam endereço, cabeçalho nem chave."""

    def __init__(self, chave: str, segredo: str, cliente=None):
        self.chave, self._segredo = chave, segredo.encode()
        self.cliente = cliente or httpx.Client(timeout=10)
        self.desvio_ms = 0
        self._barrado_ate = 0.0       # depois de um 429/418 nenhum pedido sai antes disto

    def __call__(self, metodo: str, caminho: str, assinado: bool = True, prazo: float | None = None, **params):
        falta = self._barrado_ate - time.monotonic()
        if falta > 0:
            raise Limite(429, int(falta) + 1)
        url = REST + caminho
        if assinado:
            params |= {"timestamp": int(time.time() * 1000) + self.desvio_ms, "recvWindow": 10000}
        q = urlencode(params)
        if assinado:
            q += "&signature=" + hmac.new(self._segredo, q.encode(), hashlib.sha256).hexdigest()
        try:
            # Criar e cancelar rodam no laço do robô: resposta curta (sem resposta = conferido depois).
            r = self.cliente.request(metodo, url + ("?" + q if q else ""), timeout=prazo or (10 if metodo == "GET" else 5 if params.get("type") == "MARKET" else CURTO_S),
                                     headers={"X-MBX-APIKEY": self.chave} if assinado else {})
            if r.status_code in (429, 418):      # antes do json(): o corpo pode nem ser JSON
                pedido = str(r.headers.get("Retry-After", ""))
                espera = max(int(pedido), 5) if pedido.isdigit() else 300
                self._barrado_ate = time.monotonic() + espera
                raise Limite(r.status_code, espera)
            corpo = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise Incerto(f"sem resposta da Binance ({type(e).__name__})") from None
        desconhecido = isinstance(corpo, dict) and corpo.get("code") in (-1006, -1007)   # "status de execução desconhecido"
        if r.status_code >= 500 or r.status_code == 408 or desconhecido:
            raise Incerto(f"Binance sem confirmar o pedido ({r.status_code})")
        if r.status_code >= 400:
            if corpo.get("code") == -1021:          # relógio do PC adiantado/atrasado
                self.acertar_relogio()
            raise Recusa(corpo.get("code"), corpo.get("msg"))
        return corpo

    def acertar_relogio(self):
        self.desvio_ms = self("GET", "/api/v3/time", assinado=False)["serverTime"] - int(time.time() * 1000)


def ler_regras(api: Api, simbolo: str) -> RegrasPar:
    s = api("GET", "/api/v3/exchangeInfo", assinado=False, symbol=simbolo)["symbols"][0]
    f = {x["filterType"]: x for x in s["filters"]}
    n = f.get("NOTIONAL") or f["MIN_NOTIONAL"]
    return RegrasPar(simbolo, s["baseAsset"], s["quoteAsset"], D(f["PRICE_FILTER"]["tickSize"]).normalize(),
                     D(f["LOT_SIZE"]["stepSize"]).normalize(), D(f["LOT_SIZE"]["minQty"]).normalize(),
                     D(n["minNotional"]).normalize())


def taxa_da_conta(comissao: dict) -> D:
    """Taxa total por negócio (sem o desconto em BNB): o pior caso entre maker/taker e compra/venda."""
    total = D(0)
    for grupo in ("standardCommission", "taxCommission", "specialCommission"):
        g = comissao.get(grupo) or {}
        total += max(D(g.get("maker", "0")), D(g.get("taker", "0"))) + max(D(g.get("buyer", "0")), D(g.get("seller", "0")))
    return total.normalize()


class BinanceExchange(Exchange):
    def __init__(self, regras: RegrasPar, api: Api | None = None):
        self.api, self._r = api, regras          # api=None: só leitura do que foi salvo (tela)
        self._ordens: dict[str, Ordem] = {}
        self._numero: dict[str, str] = {}        # orderId da Binance -> nosso id
        self._mercado_ids: set[str] = set()      # ordens a mercado: execuções já contadas na resposta
        self._incertas: dict[str, str] = {}      # id -> "limite"|"mercado": pedidos sem resposta
        self._fila: list[Execucao] = []
        self.recuperadas: list[Ordem] = []       # ordens nossas redescobertas: o robô precisa registrá-las
        self._sem_negocio: dict[str, int] = {}
        self._taxa_em = 0.0
        self.problemas: list[str] = []
        self._precos: dict[str, D] = {}
        self._saldos: dict[str, list[D]] = {}    # moeda -> [livre, preso]
        self._taxa = D("0.001")
        self._ultimo_trade = -1
        self._bloqueado = False                  # após um pedido sem resposta, não cria nada até conferir
        self.conferido = False                   # só aceita ordens pelo preço atual depois da 1ª conferência
        self._visto = 0.0
        self._serie = itertools.count()

    # ---------- partida ----------
    def conectar(self) -> None:
        self.api.acertar_relogio()
        s = self._r.simbolo
        self._taxa, self._taxa_em = self._ler_taxa(), time.monotonic()
        self._ler_saldos(self.api("GET", "/api/v3/account", omitZeroBalances="true"))
        if self._ultimo_trade >= 0:
            self._conferir_reinicio_da_testnet()
        else:                                     # primeira vez: o que já existia na conta não é do robô
            t = self.api("GET", "/api/v3/myTrades", symbol=s, limit=1)
            self._ultimo_trade = t[-1]["id"] if t else 0
        self._precos[s] = D(self.api("GET", "/api/v3/ticker/price", assinado=False, symbol=s)["price"])   # o salvo pode ser velho
        self._visto = time.monotonic()

    def _ler_taxa(self) -> D:
        return taxa_da_conta(self.api("GET", "/api/v3/account/commission", symbol=self._r.simbolo))

    # ---------- consultas ----------
    def regras(self, simbolo): return self._r
    def preco(self, simbolo): return self._precos[simbolo]
    def taxa(self, simbolo): return self._taxa
    def ordem(self, ordem_id): return self._ordens[ordem_id]
    def saldo(self, moeda): return self._saldos.get(moeda, [D(0), D(0)])[0]
    def saldo_preso(self, moeda): return self._saldos.get(moeda, [D(0), D(0)])[1]
    def recente(self) -> bool: return time.monotonic() - self._visto < FRESCO_S

    def ordens_abertas(self, simbolo=None):
        return [o for o in self._ordens.values() if o.status in ABERTAS and simbolo in (None, o.simbolo)]

    def _ler_saldos(self, conta):
        self._saldos = {b["asset"]: [D(b["free"]), D(b["locked"])] for b in conta["balances"]
                        if b["asset"] in (self._r.moeda_base, self._r.moeda_cotacao, "BNB")}

    # ---------- ordens ----------
    def _novo_id(self) -> str:
        return f"{PREFIXO}{int(time.time() * 1000):x}-{next(self._serie)}"

    def _validar(self, preco: D, qtd: D):
        r = self._r
        if preco <= 0 or preco % r.passo_preco:
            raise ErroOrdem(f"Preço fora do passo ({r.passo_preco})")
        if qtd < r.qtd_minima or qtd % r.passo_qtd:
            raise ErroOrdem(f"Quantidade inválida (mín. {r.qtd_minima}, passo {r.passo_qtd})")
        if preco * qtd < r.valor_minimo:
            raise ErroOrdem(f"Valor da ordem abaixo do mínimo ({r.valor_minimo})")

    def criar_ordem(self, simbolo, lado, preco, quantidade, estrategia=None, degrau=None):
        self._validar(preco, quantidade)
        atual = self._precos[simbolo]
        if (lado == "BUY" and preco >= atual) or (lado == "SELL" and preco <= atual):
            raise ErroOrdem("Ordem executaria na hora; use preço melhor que o de mercado")   # sem gastar pedido
        if self._bloqueado:
            raise ErroOrdem("Conferindo um pedido sem resposta antes de criar outra ordem")
        cid = self._novo_id()
        try:
            r = self.api("POST", "/api/v3/order", symbol=simbolo, side=lado, type="LIMIT_MAKER",
                         quantity=format(quantidade, "f"), price=format(preco, "f"),
                         newClientOrderId=cid, newOrderRespType="ACK")
        except Incerto:
            self._incertas[cid], self._bloqueado = "limite", True
            raise
        o = Ordem(cid, simbolo, lado, preco, quantidade, estrategia=estrategia, degrau=degrau)
        self._ordens[cid], self._numero[str(r["orderId"])] = o, cid
        return o

    def cancelar_ordem(self, ordem_id):
        o = self._ordens.get(ordem_id)
        if o is None or o.status not in ABERTAS:
            raise ErroOrdem("Ordem não está aberta")
        try:
            r = self.api("DELETE", "/api/v3/order", symbol=o.simbolo, origClientOrderId=ordem_id)
        except Recusa as e:
            self._ler_trades(self._buscar_trades())     # provavelmente já executou
            raise ErroOrdem(str(e)) from None
        feito = D(r.get("executedQty", "0"))
        if feito > o.executada:                     # executou um pedaço que ainda não vimos
            self._ler_trades(self._buscar_trades())
        if o.status != "EXECUTADA" and o.executada >= feito:   # sem os negócios, continua em aberto para conferir
            o.status = "CANCELADA"
        return o

    def reservar_mercado(self, simbolo, quantidade):
        self._validar(self._precos[simbolo], quantidade)
        if self._bloqueado:
            raise ErroOrdem("Ainda conferindo um pedido sem resposta; tente de novo em instantes")
        cid = self._novo_id()
        self._incertas[cid] = "mercado"
        return cid

    def ordem_a_mercado(self, simbolo, lado, quantidade, cid=None):
        cid = cid or self.reservar_mercado(simbolo, quantidade)
        try:
            r = self.api("POST", "/api/v3/order", symbol=simbolo, side=lado, type="MARKET",
                         quantity=format(quantidade, "f"), newClientOrderId=cid, newOrderRespType="FULL")
        except Incerto:
            self._bloqueado = True
            raise SemResposta("A Binance não respondeu à ordem a mercado; não vou repetir. Vou conferir.") from None
        except ErroOrdem:                       # recusa clara: nada foi feito
            del self._incertas[cid]
            raise
        del self._incertas[cid]
        self._mercado_ids.add(str(r["orderId"]))
        fills, qtd = r.get("fills") or [], D(r["executedQty"])
        if not fills or not qtd:
            raise ErroOrdem(f"A ordem a mercado não executou ({r.get('status')})")
        if qtd < quantidade:
            self.problemas.append(f"A ordem a mercado executou só {qtd} de {quantidade}.")
        return Execucao(cid, simbolo, lado, D(r["cummulativeQuoteQty"]) / qtd, qtd,
                        sum(D(f["commission"]) for f in fills), fills[0]["commissionAsset"], r["transactTime"])

    # ---------- sincronização ----------
    def _buscar_trades(self):
        return self.api("GET", "/api/v3/myTrades", symbol=self._r.simbolo, fromId=self._ultimo_trade + 1, limit=1000)

    def buscar(self, antes: set[str] | None = None):
        """Só rede. Primeiro as abertas, depois as execuções: quem sumiu das abertas já tem a execução na lista."""
        antes = {o.id for o in self.ordens_abertas()} if antes is None else antes
        abertas = self.api("GET", "/api/v3/openOrders", symbol=self._r.simbolo)
        trades = self._buscar_trades()
        conta = self.api("GET", "/api/v3/account", omitZeroBalances="true")
        taxa = self._ler_taxa() if time.monotonic() - self._taxa_em > 3600 else None
        return antes, abertas, trades, conta, taxa

    def _recuperar(self, t) -> str | None:
        """Negócio de ordem que não está no registro. Se for nossa (pedido sem resposta, queda no meio), passa a contar."""
        try:
            info = self.api("GET", "/api/v3/order", prazo=CURTO_S, symbol=self._r.simbolo, orderId=t["orderId"])
        except Recusa as e:
            if e.codigo != -2013:
                raise
            return None
        cid = str(info.get("clientOrderId", ""))
        if not cid.startswith(PREFIXO):
            return None
        o = self._ordens.get(cid)
        if o is None:
            limite = D(info.get("price") or "0")
            # degrau=0 marca a ordem a mercado: não é ordem de grade, a grade não a adota
            o = self._ordens[cid] = Ordem(cid, self._r.simbolo, info["side"], limite or D(t["price"]), D(info["origQty"]),
                                          degrau=None if limite else 0)
            self.recuperadas.append(o)
        self._numero[str(t["orderId"])] = cid
        self.problemas.append(f"Uma ordem sem resposta executou na Binance ({t['qty']} a {t['price']}) e entrou na conta.")
        return cid

    def _ler_trades(self, trades):
        for t in trades:
            if t["id"] <= self._ultimo_trade:
                continue
            numero = str(t["orderId"])
            cid = self._numero.get(numero)
            if cid is None and numero not in self._mercado_ids:
                cid = self._recuperar(t)
            self._ultimo_trade = t["id"]
            if cid is None:
                continue
            o, qtd = self._ordens[cid], D(t["qty"])
            o.executada += qtd
            if o.executada >= o.quantidade:
                o.status = "EXECUTADA"
            elif o.status == "ABERTA":
                o.status = "PARCIAL"
            self._fila.append(Execucao(cid, o.simbolo, o.lado, D(t["price"]), qtd, D(t["commission"]),
                                       t["commissionAsset"], t["time"]))

    def aplicar(self, bruto, em_uso: set[str]):
        """`em_uso`: ids que a grade referencia. Ordem nossa aberta fora dessa lista é órfã e é cancelada."""
        antes, abertas, trades, conta, taxa = bruto
        if taxa is not None:
            self._taxa, self._taxa_em = taxa, time.monotonic()
        self._ler_trades(trades)
        self._ler_saldos(conta)
        vivas = set()
        for a in abertas:
            cid = a["clientOrderId"]
            vivas.add(cid)
            ja_tratada = cid in self._ordens and self._ordens[cid].status not in ABERTAS   # cancelada depois da foto
            if cid.startswith(PREFIXO) and cid not in em_uso and cid not in self._incertas and not ja_tratada:
                r = self.api("DELETE", "/api/v3/order", symbol=self._r.simbolo, origClientOrderId=cid)
                feito, o = D(r.get("executedQty") or "0"), self._ordens.get(cid)
                if o and o.executada >= feito:            # só dá por cancelada com o que executou já contado
                    o.status = "CANCELADA"
                elif not o and feito:
                    self._incertas[cid] = "limite"        # só libera quando os negócios chegarem
        for cid in antes - vivas:                # sumiu das abertas sem executar por inteiro
            o = self._ordens.get(cid)
            if o is None or o.status not in ABERTAS:
                continue
            info = self._consultar(cid)
            estado = info and info["status"]
            faltam = info and D(info.get("executedQty") or "0") > o.executada
            if estado == "FILLED" or faltam:     # executada: os negócios chegam na próxima consulta...
                self._sem_negocio[cid] = self._sem_negocio.get(cid, 0) + 1
                if self._sem_negocio[cid] >= 5:  # ...se não chegarem, não dá para fazer a conta
                    o.status = "CANCELADA"
                    self.problemas.append(f"A ordem de {o.lado} a {o.preco} consta como executada na Binance, mas sem os negócios. Confira o saldo.")
                    self._conferir_reinicio_da_testnet()
            elif estado in (None, "CANCELED", "EXPIRED", "EXPIRED_IN_MATCH", "REJECTED"):
                o.status = "CANCELADA"
                self.problemas.append(f"A ordem de {o.lado} a {o.preco} sumiu da Binance ({estado or 'não existe mais'}).")
                if estado is None:
                    self._conferir_reinicio_da_testnet()
        for cid in list(self._incertas):
            info = self._consultar(cid)
            if info and info["status"] in ("NEW", "PARTIALLY_FILLED"):
                self.api("DELETE", "/api/v3/order", symbol=self._r.simbolo, origClientOrderId=cid)
                continue                          # confirma no próximo giro
            feito = D(info.get("executedQty") or "0") if info else D(0)
            if feito and (cid not in self._ordens or self._ordens[cid].executada < feito):
                if not self._de_antes_deste_banco(info, feito):
                    continue                      # os negócios ainda não chegaram: continua sem criar nada
                if o := self._ordens.get(cid):    # parte antes e parte depois deste banco: nada mais vai chegar
                    o.status = "CANCELADA"
                self.problemas.append(f"Uma ordem antiga do robô, de antes deste banco, tinha executado {feito}. "
                                      "Ela foi encerrada; confira o saldo da conta.")
            if not info and time.time() * 1000 - int(cid[len(PREFIXO):].split("-")[0], 16) < PRAZO_INCERTO_MS:
                continue                          # "não existe" ainda não é definitivo: o pedido pode estar a caminho
            del self._incertas[cid]
        self._bloqueado, self._visto = bool(self._incertas), time.monotonic()
        self.conferido = True

    def _de_antes_deste_banco(self, info: dict, feito: D) -> bool:
        """Todos os negócios da ordem já eram anteriores ao ponto de onde este banco começou a ler: nunca vão chegar."""
        t = self.api("GET", "/api/v3/myTrades", prazo=CURTO_S, symbol=self._r.simbolo, orderId=info["orderId"])
        return sum((D(x["qty"]) for x in t), D(0)) >= feito and all(x["id"] <= self._ultimo_trade for x in t)

    def _conferir_reinicio_da_testnet(self):
        """A Testnet zera todo mês e a numeração dos negócios recomeça: sem isto, o robô ficaria cego."""
        t = self.api("GET", "/api/v3/myTrades", prazo=CURTO_S, symbol=self._r.simbolo, limit=1)
        ultimo = t[-1]["id"] if t else -1
        if ultimo < self._ultimo_trade:
            self._ultimo_trade, self._numero, self._mercado_ids = ultimo, {}, set()
            self.problemas.append("A Testnet foi zerada pela Binance: os saldos da conta mudaram. Confira antes de continuar.")

    def _consultar(self, cid: str) -> dict | None:
        try:
            return self.api("GET", "/api/v3/order", prazo=CURTO_S, symbol=self._r.simbolo, origClientOrderId=cid)
        except Recusa as e:
            if e.codigo == -2013:                # não existe
                return None
            raise

    def sem_desfecho(self, simbolo) -> bool:
        return bool(self.ordens_abertas(simbolo) or self._incertas)

    def tomar_recuperadas(self) -> list[Ordem]:
        achadas, self.recuperadas = self.recuperadas, []
        return achadas

    def drenar(self) -> list[Execucao]:
        fila, self._fila = self._fila, []
        return fila

    def definir_preco(self, simbolo, preco, tempo_ms=None):
        self._precos[simbolo] = preco
        return self.drenar()

    # ---------- persistência (mesma transação do estado do robô) ----------
    def salvar(self, con, commit: bool = True) -> None:
        abertas = {o.id for o in self.ordens_abertas()}
        for cid in [c for c in self._ordens if c not in abertas][:-200]:
            del self._ordens[cid]
        self._numero = {n: c for n, c in self._numero.items() if c in self._ordens}
        txt = lambda d: {k: str(v) if isinstance(v, D) else v for k, v in d.items()}
        estado = {"regras": txt(asdict(self._r)), "ordens": [txt(asdict(o)) for o in self._ordens.values()],
                  "numero": self._numero, "mercado": sorted(self._mercado_ids)[-200:], "incertas": self._incertas,
                  "fila": [txt(asdict(e)) for e in self._fila], "precos": txt(self._precos), "taxa": str(self._taxa),
                  "saldos": {m: [str(a), str(b)] for m, (a, b) in self._saldos.items()}, "ultimo_trade": self._ultimo_trade}
        con.execute("INSERT OR REPLACE INTO settings VALUES ('binance_state', ?)", (json.dumps(estado),))
        if commit:
            con.commit()

    @classmethod
    def carregar(cls, con, api: Api | None = None, regras: RegrasPar | None = None) -> "BinanceExchange | None":
        l = con.execute("SELECT valor FROM settings WHERE chave='binance_state'").fetchone()
        if l is None:
            return None
        e = json.loads(l[0])
        r = regras or RegrasPar(**{k: D(v) if k not in ("simbolo", "moeda_base", "moeda_cotacao") else v
                                   for k, v in e["regras"].items()})
        ex = cls(r, api)
        for o in e["ordens"]:
            ex._ordens[o["id"]] = Ordem(**{**o, "preco": D(o["preco"]), "quantidade": D(o["quantidade"]), "executada": D(o["executada"])})
        ex._numero, ex._mercado_ids, ex._incertas = e["numero"], set(e["mercado"]), e["incertas"]
        ex._fila = [Execucao(**{**x, "preco": D(x["preco"]), "quantidade": D(x["quantidade"]), "taxa": D(x["taxa"])}) for x in e["fila"]]
        ex._precos = {k: D(v) for k, v in e["precos"].items()}
        ex._saldos = {m: [D(a), D(b)] for m, (a, b) in e["saldos"].items()}
        ex._taxa, ex._ultimo_trade = D(e["taxa"]), e["ultimo_trade"]
        ex._bloqueado = bool(ex._incertas)
        return ex
