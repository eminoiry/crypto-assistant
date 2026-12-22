"""Exchange simulada: carteira virtual, ordens limite e taxa cobrada na moeda RECEBIDA
(como a Binance faz). Provisório: taxa descontada da própria moeda, sem BNB (gatilho A)."""
import itertools
import json
import time
from decimal import Decimal

from dataclasses import asdict
from backend.exchange.base import Exchange, Execucao, Ordem, RegrasPar, ErroOrdem

TAXA_PADRAO = Decimal("0.001")  # 0,10%. Na Binance real será lida da conta (fase 11).


def _multiplo(valor: Decimal, passo: Decimal) -> bool:
    return valor % passo == 0


class PaperExchange(Exchange):
    def __init__(self, saldos: dict[str, Decimal], regras: list[RegrasPar],
                 precos: dict[str, Decimal], taxa: Decimal = TAXA_PADRAO):
        self._livre = dict(saldos)
        self._preso: dict[str, Decimal] = {}
        self._regras = {r.simbolo: r for r in regras}
        self._precos = dict(precos)
        self._taxa = taxa
        self._ordens: dict[str, Ordem] = {}
        self._ids = itertools.count(1)
        self.execucoes: list[Execucao] = []

    # --- consultas ---
    def regras(self, simbolo): return self._regras[simbolo]
    def preco(self, simbolo): return self._precos[simbolo]
    def taxa(self, simbolo): return self._taxa
    def ordem(self, ordem_id): return self._ordens[ordem_id]
    def saldo(self, moeda): return self._livre.get(moeda, Decimal(0))
    def saldo_preso(self, moeda): return self._preso.get(moeda, Decimal(0))

    def ordens_abertas(self, simbolo=None):
        return [o for o in self._ordens.values()
                if o.status in ("ABERTA", "PARCIAL") and simbolo in (None, o.simbolo)]

    # --- ordens ---
    def _moeda_e_valor(self, o: Ordem, qtd: Decimal | None = None) -> tuple[str, Decimal]:
        """Moeda e valor presos para `qtd` (padrão: a quantidade ainda não executada)."""
        r = self._regras[o.simbolo]
        qtd = o.quantidade - o.executada if qtd is None else qtd
        return (r.moeda_cotacao, o.preco * qtd) if o.lado == "BUY" else (r.moeda_base, qtd)

    def criar_ordem(self, simbolo, lado, preco, quantidade, estrategia=None, degrau=None):
        if simbolo not in self._regras:
            raise ErroOrdem(f"Par desconhecido: {simbolo}")
        if lado not in ("BUY", "SELL"):
            raise ErroOrdem("Lado deve ser BUY ou SELL")
        r = self._regras[simbolo]
        if preco <= 0 or not _multiplo(preco, r.passo_preco):
            raise ErroOrdem(f"Preço fora do passo ({r.passo_preco})")
        if quantidade < r.qtd_minima or not _multiplo(quantidade, r.passo_qtd):
            raise ErroOrdem(f"Quantidade inválida (mín. {r.qtd_minima}, passo {r.passo_qtd})")
        if preco * quantidade < r.valor_minimo:
            raise ErroOrdem(f"Valor da ordem abaixo do mínimo ({r.valor_minimo})")
        atual = self._precos[simbolo]
        if (lado == "BUY" and preco >= atual) or (lado == "SELL" and preco <= atual):
            # Como LIMIT_MAKER da Binance: ordem que cruzaria o mercado é recusada (garante taxa maker).
            raise ErroOrdem("Ordem executaria na hora; use preço melhor que o de mercado")
        o = Ordem(str(next(self._ids)), simbolo, lado, preco, quantidade,
                  estrategia=estrategia, degrau=degrau)
        moeda, valor = self._moeda_e_valor(o)
        if self.saldo(moeda) < valor:
            raise ErroOrdem(f"Saldo insuficiente de {moeda}")
        self._livre[moeda] -= valor           # prende o saldo até executar/cancelar
        self._preso[moeda] = self.saldo_preso(moeda) + valor
        self._ordens[o.id] = o
        return o

    def ordem_a_mercado(self, simbolo, lado, quantidade, tempo_ms=None, cid=None):
        if simbolo not in self._regras or lado not in ("BUY", "SELL"):
            raise ErroOrdem("Par ou lado inválido")
        r, preco = self._regras[simbolo], self._precos[simbolo]
        if quantidade < r.qtd_minima or not _multiplo(quantidade, r.passo_qtd) or preco * quantidade < r.valor_minimo:
            raise ErroOrdem("Quantidade inválida para ordem a mercado")
        paga, valor = (r.moeda_cotacao, preco * quantidade) if lado == "BUY" else (r.moeda_base, quantidade)
        if self.saldo(paga) < valor:
            raise ErroOrdem(f"Saldo insuficiente de {paga}")
        recebe, bruto = (r.moeda_base, quantidade) if lado == "BUY" else (r.moeda_cotacao, preco * quantidade)
        taxa = bruto * self._taxa
        self._livre[paga] -= valor
        self._livre[recebe] = self.saldo(recebe) + bruto - taxa
        ex = Execucao(f"M{next(self._ids)}", simbolo, lado, preco, quantidade, taxa, recebe,
                      tempo_ms or int(time.time() * 1000))
        self.execucoes.append(ex)
        return ex

    def cancelar_ordem(self, ordem_id):
        o = self._ordens.get(ordem_id)
        if o is None or o.status not in ("ABERTA", "PARCIAL"):
            raise ErroOrdem("Ordem não está aberta")
        moeda, valor = self._moeda_e_valor(o)
        self._preso[moeda] -= valor
        self._livre[moeda] = self.saldo(moeda) + valor
        o.status = "CANCELADA"
        return o

    # --- simulação ---
    def definir_preco(self, simbolo: str, preco: Decimal, tempo_ms: int | None = None) -> list[Execucao]:
        """Move o preço de mercado e executa as ordens limite que ele cruzou."""
        self._precos[simbolo] = preco
        feitas = []
        for o in list(self.ordens_abertas(simbolo)):
            if (o.lado == "BUY" and preco <= o.preco) or (o.lado == "SELL" and preco >= o.preco):
                feitas.append(self._executar(o, o.quantidade - o.executada,
                                             tempo_ms or int(time.time() * 1000)))
        return feitas

    def executar_parcial(self, ordem_id: str, qtd: Decimal, tempo_ms: int | None = None) -> Execucao:
        """Simula execução de só parte da ordem (para testar ordens parciais)."""
        o = self._ordens[ordem_id]
        if o.status not in ("ABERTA", "PARCIAL") or not 0 < qtd <= o.quantidade - o.executada:
            raise ErroOrdem("Quantidade parcial inválida")
        return self._executar(o, qtd, tempo_ms or int(time.time() * 1000))

    def _executar(self, o: Ordem, qtd: Decimal, tempo_ms: int) -> Execucao:
        r = self._regras[o.simbolo]
        moeda_paga, valor_pago = self._moeda_e_valor(o, qtd)
        self._preso[moeda_paga] -= valor_pago
        if o.lado == "BUY":
            moeda_recebida, bruto = r.moeda_base, qtd
        else:
            moeda_recebida, bruto = r.moeda_cotacao, o.preco * qtd
        taxa = bruto * self._taxa
        self._livre[moeda_recebida] = self.saldo(moeda_recebida) + bruto - taxa
        o.executada += qtd
        o.status = "EXECUTADA" if o.executada == o.quantidade else "PARCIAL"
        ex = Execucao(o.id, o.simbolo, o.lado, o.preco, qtd, taxa, moeda_recebida, tempo_ms)
        self.execucoes.append(ex)
        return ex

    # --- persistência (a carteira simulada sobrevive a reinícios) ---
    def salvar(self, con, commit: bool = True) -> None:
        """Grava saldos, preços e ordens na tabela settings (Decimal como texto)."""
        abertas = {o.id for o in self.ordens_abertas()}
        for i in [i for i in self._ordens if i not in abertas][:-200]:   # as 200 últimas fechadas bastam
            del self._ordens[i]
        proximo = next(self._ids)                  # as ordens a mercado também gastam número
        self._ids = itertools.count(proximo)
        estado = {
            "proximo": proximo,
            "livre": {k: str(v) for k, v in self._livre.items()},
            "preso": {k: str(v) for k, v in self._preso.items()},
            "precos": {k: str(v) for k, v in self._precos.items()},
            "taxa": str(self._taxa),
            "ordens": [{k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(o).items()}
                       for o in self._ordens.values()],
        }
        con.execute("INSERT OR REPLACE INTO settings VALUES ('paper_state', ?)", (json.dumps(estado),))
        if commit:
            con.commit()

    @classmethod
    def carregar(cls, con, regras: list[RegrasPar]) -> "PaperExchange | None":
        """Reconstrói a exchange salva; devolve None se nunca foi salva."""
        linha = con.execute("SELECT valor FROM settings WHERE chave='paper_state'").fetchone()
        if linha is None:
            return None
        e = json.loads(linha[0])
        D = Decimal
        ex = cls({k: D(v) for k, v in e["livre"].items()}, regras,
                 {k: D(v) for k, v in e["precos"].items()}, D(e["taxa"]))
        ex._preso = {k: D(v) for k, v in e["preso"].items()}
        for o in e["ordens"]:
            ex._ordens[o["id"]] = Ordem(**{**o, "preco": D(o["preco"]), "quantidade": D(o["quantidade"]),
                                           "executada": D(o["executada"])})
        ex._ids = itertools.count(max(e.get("proximo", 1), max((int(i) for i in ex._ordens), default=0) + 1))
        return ex
