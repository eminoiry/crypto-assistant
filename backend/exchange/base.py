"""Interface única de exchange (síncrona de propósito; o motor assíncrono busca a conta via asyncio.to_thread). As estratégias só conhecem isto (Paper e Binance a implementam)."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal


class ErroOrdem(Exception):
    """Ordem recusada (regra do par, saldo insuficiente...)."""


class SemResposta(ErroOrdem):
    """O pedido foi enviado e não houve confirmação: pode ter sido feito."""


@dataclass(frozen=True)
class RegrasPar:
    simbolo: str            # ex.: BTCUSDT
    moeda_base: str         # BTC
    moeda_cotacao: str      # USDT
    passo_preco: Decimal    # tick size
    passo_qtd: Decimal      # step size
    qtd_minima: Decimal
    valor_minimo: Decimal   # preço * quantidade mínimo


@dataclass
class Ordem:
    id: str
    simbolo: str
    lado: str               # "BUY" ou "SELL"
    preco: Decimal
    quantidade: Decimal
    executada: Decimal = Decimal(0)  # quantidade já executada (ordens parciais)
    status: str = "ABERTA"  # ABERTA, PARCIAL, EXECUTADA, CANCELADA
    estrategia: str | None = None
    degrau: int | None = None


@dataclass(frozen=True)
class Execucao:
    ordem_id: str
    simbolo: str
    lado: str
    preco: Decimal
    quantidade: Decimal     # quantidade negociada da moeda base
    taxa: Decimal
    moeda_taxa: str         # moeda em que a taxa foi cobrada
    tempo_ms: int


class Exchange(ABC):
    @abstractmethod
    def regras(self, simbolo: str) -> RegrasPar: ...

    @abstractmethod
    def preco(self, simbolo: str) -> Decimal: ...

    @abstractmethod
    def taxa(self, simbolo: str) -> Decimal:
        """Taxa por operação (ex.: 0.001 = 0,10%). Nunca fixa: a Binance real lê da conta."""

    @abstractmethod
    def ordem(self, ordem_id: str) -> Ordem:
        """Consulta uma ordem por id (usado para reconciliar após reinício)."""

    @abstractmethod
    def saldo(self, moeda: str) -> Decimal:
        """Saldo livre (sem o que está preso em ordens abertas)."""

    @abstractmethod
    def criar_ordem(self, simbolo: str, lado: str, preco: Decimal, quantidade: Decimal,
                    estrategia: str | None = None, degrau: int | None = None) -> Ordem: ...

    @abstractmethod
    def ordem_a_mercado(self, simbolo: str, lado: str, quantidade: Decimal) -> "Execucao":
        """Compra/venda imediata (taxa de taker). Só usada em ações confirmadas pelo usuário."""

    @abstractmethod
    def cancelar_ordem(self, ordem_id: str) -> Ordem: ...

    def reservar_mercado(self, simbolo, quantidade) -> str | None:
        """Corretora real: id anotado antes de enviar uma ordem a mercado. Simulação não precisa."""
        return None

    def sem_desfecho(self, simbolo: str) -> bool:
        """Há ordem nossa que ainda pode executar?"""
        return bool(self.ordens_abertas(simbolo))

    def tomar_recuperadas(self) -> list["Ordem"]:
        """Ordens nossas redescobertas na corretora (resposta perdida, queda) e ainda não entregues ao motor."""
        return []

    def drenar(self) -> list["Execucao"]:
        """Execuções que já chegaram e ainda não foram entregues ao motor (só a corretora real tem fila)."""
        return []

    @abstractmethod
    def ordens_abertas(self, simbolo: str | None = None) -> list[Ordem]: ...
