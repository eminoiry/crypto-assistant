"""Motor de grid base (3+3). Estratégias específicas herdam desta classe.

Regras de tamanho da ordem oposta (sempre calculadas pelas execuções REAIS, já sem taxa):
- Venda executada em k -> compra em k-1 gastando TODO o USDT recebido  (sobra mais moeda).
- Compra executada em k -> venda em k+1 vendendo SÓ a moeda necessária para recuperar o USDT gasto
  (a moeda extra fica na carteira = lucro em moeda). Quantidades arredondam para baixo.
Decisões do usuário (gatilho B): lucro = patrimônio final − inicial EM MOEDA (pode ser negativo);
USDT do robô = valor reservado + vendas; nada fora disso é tocado.
Invariante: no máximo 1 ordem por degrau; ordens + pendentes = 2 * passos.
"""
import json
import time
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING

from backend.exchange.base import ErroOrdem, Exchange, SemResposta

PARADO, OPERANDO, PAUSADO_SL, ENCERRADO_SG = "PARADO", "OPERANDO", "PAUSADO_SL", "ENCERRADO_SG"


def _passo(valor: Decimal, passo: Decimal, modo) -> Decimal:
    return (valor / passo).to_integral_value(rounding=modo) * passo


def _texto(v: Decimal) -> str:
    """Quantia para ler: até 8 casas, sem zeros sobrando."""
    return f"{v:.8f}".rstrip("0").rstrip(".")


@dataclass
class Nivel:
    ordem: str | None = None       # id da ordem aberta neste degrau
    lado: str | None = None
    pend: dict | None = None       # ordem que ainda não pôde ser criada {"lado","qtd","ciclo"}
    ciclo: bool = False            # esta ordem fecha um ciclo (compra+venda)
    acum_quote: Decimal = Decimal(0)   # USDT gasto (compra) ou recebido líquido (venda)
    acum_base: Decimal = Decimal(0)    # moeda líquida recebida (compra) ou vendida (venda)

    def para_dict(self):
        return {"ordem": self.ordem, "lado": self.lado, "pend": self.pend, "ciclo": self.ciclo,
                "acum_quote": str(self.acum_quote), "acum_base": str(self.acum_base)}

    @classmethod
    def de_dict(cls, d):
        return cls(d["ordem"], d["lado"], d["pend"], d["ciclo"], Decimal(d["acum_quote"]), Decimal(d["acum_base"]))


def _ler_resultado_sg(r: dict | None) -> dict | None:
    """O resultado do Stop-Gain vai ao banco como texto; aqui volta a Decimal (a tela precisa dele depois de recarregar)."""
    if not r:
        return None
    dec = lambda v: Decimal(v)
    b = r.get("conversao_bloqueada")
    return {**r, **{k: dec(r[k]) for k in ("preco", "lucro_em_moeda", "lucro_total_em_moeda", "lucro_vendido") if k in r},
            "conversao_bloqueada": ({**b, "lucro_operacao": dec(b["lucro_operacao"]), "lucro_total": dec(b["lucro_total"])} if b else None)}


class GridBase:
    estrategia = "base"

    def __init__(self, ex: Exchange, simbolo: str, qtd_total: Decimal, usdt_reservado: Decimal,
                 espaco=Decimal("0.05"), passos: int = 3, sl: Decimal | None = None, sg: Decimal | None = None,
                 con=None, dados_ok=lambda: True, converter_lucro: bool = False):
        self.ex, self.simbolo, self.con, self.dados_ok = ex, simbolo, con, dados_ok
        self.qtd_total, self.espaco, self.passos = qtd_total, espaco, passos
        self.usdt_reservado, self.converter_lucro = usdt_reservado, converter_lucro
        self.base_robo = self.quote_robo = Decimal(0)   # carteira do ROBÔ (inclui o que está preso em ordens)
        self.base0 = self.quote0 = Decimal(0)            # ponto de partida, para comparar com "só segurar"
        self.parada = Decimal(0)                         # moeda do robô fora desta operação
        self.resultado_sg: dict | None = None
        self.fill_ini = 0                       # só as execuções com id maior que este são desta operação
        self.ordem_avulsa: str | None = None   # recompra limite pedida pelo usuário (fora da grade)
        self._achadas: list = []                # ordens redescobertas na corretora, ainda sem degrau
        self._sl_param, self._sg_param = sl, sg
        self.estado = PARADO
        self.p0 = Decimal(0)
        self.sl = self.sg = Decimal(0)
        self.niveis: dict[int, Nivel] = {}
        self.ciclos = 0                         # da OPERAÇÃO ATUAL
        self.taxas: dict[str, Decimal] = {}     # da OPERAÇÃO ATUAL
        # TOTAL ACUMULADO: operações anteriores (reiniciar / troca de modo não zeram nada aqui)
        self.hist = {"ciclos": 0, "taxas": {}, "operacoes": 0}
        self.base_total0 = self.quote_total0 = Decimal(0)   # ponto de partida da PRIMEIRA operação
        self.ultima_vela_ms = 0                 # última vela de mercado já processada (para retomar após queda)
        self.pausado = False                    # pausa de criação de ordens (persistida)
        self.alerta_alta = False                # aviso de alta forte já enviado nesta operação
        self.r = ex.regras(simbolo)

    # ---------- preços ----------
    def _preco(self, k: int, lado: str) -> Decimal:
        """Preço do degrau k; compra arredonda para baixo e venda para cima (nunca piora o preço)."""
        bruto = self.p0 * (1 + self.espaco) ** k
        return _passo(bruto, self.r.passo_preco, ROUND_FLOOR if lado == "BUY" else ROUND_CEILING)

    # ---------- início / fim ----------
    def iniciar(self, preco: Decimal, reinicio: bool = False, manter_parada: bool = False) -> None:
        """Começa uma operação. Com reinicio=True mantém a carteira e o histórico acumulado (só zera a operação atual)."""
        if not self.dados_ok():
            raise ErroOrdem("Dados de mercado desatualizados: não dá para iniciar agora.")
        taxa = self.ex.taxa(self.simbolo)
        if self.espaco <= 2 * taxa:
            raise ErroOrdem(f"Espaçamento {self.espaco} não cobre as taxas de ida e volta ({2 * taxa}).")
        self.p0 = _passo(preco, self.r.passo_preco, ROUND_FLOOR)
        self.sl = self._sl_param or _passo(self.p0 * (1 + self.espaco) ** -(self.passos + 1), self.r.passo_preco, ROUND_FLOOR)
        self.sg = self._sg_param or _passo(self.p0 * (1 + self.espaco) ** (self.passos + 1), self.r.passo_preco, ROUND_CEILING)
        q = _passo(self.qtd_total / self.passos, self.r.passo_qtd, ROUND_FLOOR)
        menor_compra = min(self._preco(-i, "BUY") * q for i in range(1, self._n_compras() + 1))
        if q < self.r.qtd_minima or menor_compra < self.r.valor_minimo or self._preco(1, "SELL") * q < self.r.valor_minimo:
            raise ErroOrdem(f"Quantidade pequena demais: cada ordem precisa valer pelo menos {self.r.valor_minimo} {self.r.moeda_cotacao}.")
        usdt_necessario = sum(self._preco(-i, "BUY") * q for i in range(1, self._n_compras() + 1))
        # Decisão do usuário: o USDT do robô é o valor reservado; o resto da conta nunca é tocado.
        if self.ex.saldo(self.r.moeda_base) < q * self.passos:
            raise ErroOrdem("Saldo de moeda insuficiente para as vendas.")
        if self.usdt_reservado < usdt_necessario:
            raise ErroOrdem(f"USDT reservado insuficiente (precisa de {usdt_necessario}).")
        if self.ex.saldo(self.r.moeda_cotacao) < self.usdt_reservado:
            raise ErroOrdem("O saldo de USDT da conta é menor que o valor reservado.")
        falta_base = max(q * self.passos - self.base_robo, Decimal(0)) if reinicio else Decimal(0)
        falta_quote = max(self.usdt_reservado - self.quote_robo, Decimal(0)) if reinicio else Decimal(0)
        if self.ex.sem_desfecho(self.simbolo):
            raise ErroOrdem("Ainda há ordem sem confirmação na corretora; tente de novo em instantes.")
        if reinicio:   # fecha a operação anterior dentro do acumulado
            self.hist["ciclos"] += self.ciclos
            for m, v in self.taxas.items():
                self.hist["taxas"][m] = self.hist["taxas"].get(m, Decimal(0)) + v
            self.hist["operacoes"] += 1
        else:
            self.base_robo = self.base_total0 = q * self.passos
            self.quote_robo = self.quote_total0 = self.usdt_reservado
            self.hist = {"ciclos": 0, "taxas": {}, "operacoes": 0}
        # Aporte (decisão do usuário): o que a operação pede além do que o robô tem sai da conta e conta como
        # capital investido (nos dois lados da conta), então não aparece como lucro.
        self.base_robo += falta_base
        self.base_total0 += falta_base
        self.quote_robo += falta_quote
        self.quote_total0 += falta_quote
        # Moeda que o robô já tinha e esta operação não usa: fica parada, e "Vender" não mexe nela.
        # Só o "Iniciar operação" do usuário define o que fica parado. No reinício (manter_parada), o que a grade nova
        # não usar continua sendo moeda da operação: "Vender" vende.
        if manter_parada:
            self.parada = min(self.parada, self.base_robo)
        else:
            self.parada = self.base_robo - q * self.passos if reinicio else Decimal(0)
        if falta_base or falta_quote:
            self._evento("importante", "aporte", f"Capital colocado no robô: {_texto(falta_base)} {self.r.moeda_base} e "
                         f"{_texto(falta_quote)} {self.r.moeda_cotacao}. Não conta como lucro.")
        self.base0, self.quote0 = self.base_robo, self.quote_robo   # ponto de partida DESTA operação
        self.fill_ini = self.con.execute("SELECT COALESCE(MAX(id), 0) FROM fills").fetchone()[0] if self.con else 0
        self.ciclos, self.taxas, self.resultado_sg, self.alerta_alta = 0, {}, None, False
        self._novo_inicio()
        self.niveis = {k: Nivel() for k in range(-self.passos, self.passos + 1)}
        self.estado = OPERANDO
        self._montar_grade(q)
        self._evento("informativo", "operacao_iniciada", f"{self.simbolo}: P0={self.p0}, SL={self.sl}, SG={self.sg}")
        self._gravar()           # ANTES de enviar: se cair no meio, o robô volta e continua o início (D-035)
        self._enviar_iniciais()
        self._gravar()

    def _expirar_proposta(self) -> None:
        """Gancho: proposta pendente ao usuário não vale depois que a operação para."""

    def _n_compras(self) -> int:
        """Gancho: quantas compras a grade inicial tem (SPQVJ usa 2)."""
        return self.passos

    def _montar_grade(self, q: Decimal) -> None:
        """Gancho: marca as ordens iniciais como pendentes (3 vendas + 3 compras)."""
        for i in range(1, self.passos + 1):
            self._pendente(i, "SELL", q)
            self._pendente(-i, "BUY", q)

    def _pendente(self, k: int, lado: str, q: Decimal) -> None:
        self.niveis[k].pend = {"lado": lado, "qtd": str(q), "ciclo": False}

    def _enviar_iniciais(self) -> None:
        for k in sorted(self.niveis, key=lambda k: (abs(k), -k)):      # de dentro para fora
            n = self.niveis[k]
            if p := n.pend:
                n.pend = None      # assim _colocar avisa se a ordem for adiada
                self._colocar(k, p["lado"], Decimal(p["qtd"]), p["ciclo"])

    def _extra(self) -> dict:
        """Gancho: estado próprio da estratégia para salvar."""
        return {}

    def _restaurar_extra(self, d: dict) -> None:
        """Gancho: lê de volta o estado próprio da estratégia."""

    def _novo_inicio(self) -> None:
        """Gancho: estratégias zeram aqui o que é por operação (marcos, propostas)."""

    @property
    def operacao_id(self) -> int:
        return self.hist["operacoes"]

    def pausar(self) -> None:
        """Pausa de verdade (decisão do usuário): cancela as ordens abertas, que viram pendentes e voltam quando
        o usuário retomar no app. Nada é comprado nem vendido enquanto pausado. SL/SG e contabilidade seguem.
        Ordem parcial: a parte já executada gera a ordem oposta (pendente); o resto é cancelado.
        (A recompra limite pedida pelo usuário, fora da grade, não é tocada.)"""
        if self.pausado:
            return
        self.pausado = True      # primeiro: assim as opostas criadas abaixo ficam pendentes
        self.recolher()
        sobrou = any(n.ordem for n in self.niveis.values())
        self._evento("importante", "robo_pausado",
                     "Robô pausado, mas a corretora ainda não confirmou todos os cancelamentos; vou tentar de novo." if sobrou else
                     "Robô pausado: as ordens abertas foram canceladas (nada é comprado nem vendido) e voltam quando você retomar no app.")

    def recolher(self) -> None:
        """Cancela as ordens da grade e as transforma em pendentes. O que não confirmar fica para a próxima chamada."""
        parciais = []
        for k, n in self.niveis.items():
            if not n.ordem:
                continue
            if self.ex.ordem(n.ordem).status in ("ABERTA", "PARCIAL"):
                try:
                    self.ex.cancelar_ordem(n.ordem)
                except ErroOrdem:
                    pass
                self.processar(self.ex.drenar())      # conta o que executou antes de o cancelamento chegar
            if not n.ordem or self.ex.ordem(n.ordem).status != "CANCELADA":
                continue                             # executada (o processar() cuida) ou ainda sem confirmação
            o = self.ex.ordem(n.ordem)
            self._atualizar_ordem(n.ordem, "CANCELADA")
            resto = o.quantidade - o.executada
            migalha = o.executada < self.r.qtd_minima or o.executada * o.preco < self.r.valor_minimo
            if o.executada > 0 and not (migalha and resto >= self.r.qtd_minima and resto * o.preco >= self.r.valor_minimo):
                parciais.append((k, n.lado, n.ciclo, n.acum_quote, n.acum_base))
            else:
                n.pend = {"lado": n.lado, "qtd": str(resto), "ciclo": n.ciclo}
            n.ordem = n.lado = None
        for p in parciais:
            self._abrir_oposta(*p)

    def retomar_criacao(self) -> None:
        if self.pausado:
            self.pausado = False
            self._evento("informativo", "robo_retomado_criacao", "Criação de ordens liberada de novo.")

    def _cancelar_todas(self) -> None:
        canceladas = []
        for n in self.niveis.values():
            if n.ordem:
                try:
                    self.ex.cancelar_ordem(n.ordem)
                except ErroOrdem:
                    pass  # já executada/cancelada
                canceladas.append(n.ordem)
                n.ordem = n.lado = None
            n.pend = None
        self.processar(self.ex.drenar())      # o que executou durante o cancelamento entra na conta
        for i in canceladas:
            if self.ex.ordem(i).status == "CANCELADA":
                self._atualizar_ordem(i, "CANCELADA")

    def herdar(self, anterior: "GridBase") -> None:
        """Nova operação (talvez de outra estratégia) sobre a mesma carteira: o acumulado continua (iniciar(reinicio=True))."""
        self.hist = {"ciclos": anterior.hist["ciclos"], "operacoes": anterior.hist["operacoes"], "taxas": dict(anterior.hist["taxas"])}
        self.base_total0, self.quote_total0 = anterior.base_total0, anterior.quote_total0
        self.base_robo, self.quote_robo = anterior.base_robo, anterior.quote_robo
        self.ultima_vela_ms, self.ciclos, self.taxas = anterior.ultima_vela_ms, anterior.ciclos, dict(anterior.taxas)
        self.base0, self.quote0 = anterior.base0, anterior.quote0

    def cancelar_recompra(self) -> None:
        """Cancela a recompra limite pedida pelo usuário (fora da grade)."""
        if not self.ordem_avulsa:
            raise ErroOrdem("Não há recompra limite aberta.")
        avulsa = self.ordem_avulsa
        try:
            self.ex.cancelar_ordem(avulsa)
        except ErroOrdem:
            pass                      # já executou ou foi cancelada
        self.processar(self.ex.drenar())
        if self.ordem_avulsa and self.ex.ordem(self.ordem_avulsa).status in ("ABERTA", "PARCIAL"):
            raise ErroOrdem("A corretora não confirmou o cancelamento da recompra limite. Tente de novo.")
        if self.ex.ordem(avulsa).status == "CANCELADA":
            self._atualizar_ordem(avulsa, "CANCELADA")
        self.ordem_avulsa = None
        self._evento("informativo", "recompra_cancelada", "Recompra limite cancelada a pedido do usuário.")

    def parar_tudo(self) -> None:
        """Botão de emergência: cancela tudo e para."""
        em_uso = [n.ordem for n in self.niveis.values() if n.ordem]
        self._cancelar_todas()
        sobrou = any(self.ex.ordem(i).status in ("ABERTA", "PARCIAL") for i in em_uso)
        if self.ordem_avulsa:
            try:
                self.cancelar_recompra()
            except ErroOrdem:
                sobrou = True        # continua anotada: dá para cancelar de novo
        self._expirar_proposta()
        self.estado = PARADO
        self._evento("critico", "parada_emergencia", "Robô parado, mas a Binance não confirmou todos os cancelamentos. Se sobrar a recompra limite, cancele no app."
                     if sobrou else "Todas as ordens foram canceladas.")
        self._gravar()

    # ---------- ordens ----------
    def _colocar(self, k: int, lado: str, qtd: Decimal, ciclo: bool) -> None:
        n = self.niveis[k]
        if n.ordem:
            raise RuntimeError(f"degrau {k} já tem ordem aberta (bug do grid)")
        achada = next((o for o in self._achadas if o.lado == lado and o.preco == self._preco(k, lado)), None)
        if achada:               # esta ordem já existe na corretora (queda antes de salvar): não cria outra
            self._achadas.remove(achada)
            self._adotar(k, achada, ciclo)
            return
        # Portão ÚNICO de criação de ordens: pausa ou dados velhos viram "pendente" (plano 10.6).
        if self.pausado or not self.dados_ok():
            if n.pend is None:
                self._evento("informativo", "ordem_adiada",
                             f"degrau {k} {lado}: " + ("robô pausado" if self.pausado else "dados de mercado velhos"))
            n.pend = {"lado": lado, "qtd": str(qtd), "ciclo": ciclo}
            return
        try:
            if lado == "BUY" and self._preco(k, lado) * qtd > self._quote_livre():
                raise ErroOrdem("USDT do robô insuficiente para esta compra")
            if lado == "SELL" and qtd > self._base_livre():
                raise ErroOrdem(f"{self.r.moeda_base} do robô insuficiente para esta venda")
            o = self.ex.criar_ordem(self.simbolo, lado, self._preco(k, lado), qtd,
                                    estrategia=self.estrategia, degrau=k)
        except ErroOrdem as e:
            if n.pend is None:  # avisa só na primeira vez; tenta de novo a cada tique
                self._evento("informativo", "ordem_adiada", f"degrau {k} {lado}: {e}")
            n.pend = {"lado": lado, "qtd": str(qtd), "ciclo": ciclo}
            return
        n.ordem, n.lado, n.pend, n.ciclo = o.id, lado, None, ciclo
        n.acum_quote = n.acum_base = Decimal(0)
        self._registrar_ordem(o)

    def _adotar(self, k: int, o, ciclo: bool) -> None:
        n = self.niveis[k]
        o.estrategia, o.degrau = self.estrategia, k
        n.ordem, n.lado, n.pend, n.ciclo = o.id, o.lado, None, ciclo
        n.acum_quote = n.acum_base = Decimal(0)

    def _nivel_da_ordem(self, ordem_id: str) -> int | None:
        return next((k for k, n in self.niveis.items() if n.ordem == ordem_id), None)

    def processar(self, execucoes) -> None:
        """Recebe as execuções; só cria a ordem oposta quando a ordem estiver completa."""
        for o in self.ex.tomar_recuperadas():     # sem a linha no histórico, a execução não seria registrada
            # recuperada: degrau 0 = a mercado, None = limite. No histórico, sem degrau é o que vira "mercado".
            self._registrar_ordem(o, degrau=None if o.degrau == 0 else 0)
            if o.degrau is None:
                self._achadas.append(o)
        for o in list(self._achadas):             # o degrau que ficou pendente volta a ser o dono da ordem
            for k, n in self.niveis.items():
                if n.pend and not n.ordem and n.pend["lado"] == o.lado and self._preco(k, o.lado) == o.preco:
                    self._achadas.remove(o)
                    self._adotar(k, o, n.pend["ciclo"])
                    break
        resto = list(execucoes)
        while resto:
            soltas = {o.id for o in self._achadas}
            agora = [e for e in resto if e.ordem_id not in soltas]
            if not agora:                         # nenhum degrau reclamou: entram só na conta
                self._achadas, agora = [], resto
            resto = [e for e in resto if e.ordem_id in soltas] if agora is not resto else []
            self._processar(agora)
        self._achadas = []
        if self.ordem_avulsa and self.ex.ordem(self.ordem_avulsa).status in ("EXECUTADA", "CANCELADA"):
            self.ordem_avulsa = None

    def _processar(self, execucoes) -> None:
        tocados = []
        for e in execucoes:
            k = self._nivel_da_ordem(e.ordem_id)
            if k is None:
                # recompra limite, ou execução que chegou depois do cancelamento: entra na conta, sem ordem oposta
                self._registrar_fill(e)
                self._mover(e)
                continue
            n = self.niveis[k]
            self._registrar_fill(e)
            self._mover(e)
            valor = e.preco * e.quantidade
            if e.lado == "BUY":
                n.acum_quote += valor
                n.acum_base += e.quantidade - (e.taxa if e.moeda_taxa == self.r.moeda_base else 0)
            else:
                n.acum_quote += valor - (e.taxa if e.moeda_taxa == self.r.moeda_cotacao else 0)
                n.acum_base += e.quantidade
            if k not in tocados:
                tocados.append(k)
        # Duas fases: primeiro fecha TODOS os degraus executados, depois cria as opostas
        # (senão uma oposta poderia cair em cima de um degrau que ainda não foi fechado).
        fechados = [self._fechar(k) for k in tocados if self.ex.ordem(self.niveis[k].ordem).status == "EXECUTADA"]
        # Compra e venda no mesmo giro (PC desligado, mercado rápido) já fecharam uma volta entre si: cada par, dos
        # extremos para dentro, volta aos mesmos degraus. A regra de ±1 faria recomprar pelo preço em que vendeu.
        compras = sorted((f for f in fechados if f[1] == "BUY"), key=lambda f: f[0])
        vendas = sorted((f for f in fechados if f[1] == "SELL"), key=lambda f: f[0], reverse=True)
        pares = list(zip(compras, vendas))
        for c, v in pares:
            self._abrir_oposta(*v, c[0])     # nova compra onde comprou, com o USDT da venda
            self._abrir_oposta(*c, v[0])     # nova venda onde vendeu, com a moeda da compra
        for f in compras[len(pares):] + vendas[len(pares):]:
            self._abrir_oposta(*f)

    def _mover(self, e) -> None:
        """Atualiza a carteira do robô e as taxas com uma execução."""
        self.taxas[e.moeda_taxa] = self.taxas.get(e.moeda_taxa, Decimal(0)) + e.taxa
        valor = e.preco * e.quantidade
        if e.lado == "BUY":
            self.quote_robo -= valor
            self.base_robo += e.quantidade - (e.taxa if e.moeda_taxa == self.r.moeda_base else 0)
        else:
            self.base_robo -= e.quantidade
            self.quote_robo += valor - (e.taxa if e.moeda_taxa == self.r.moeda_cotacao else 0)

    def _quote_livre(self) -> Decimal:
        """USDT do robô que não está preso em compras abertas."""
        preso = sum((o.preco * (o.quantidade - o.executada) for o in
                     (self.ex.ordem(n.ordem) for n in self.niveis.values() if n.ordem and n.lado == "BUY")), Decimal(0))
        return self.quote_robo - preso

    def _base_livre(self) -> Decimal:
        """Moeda desta operação que não está presa em vendas abertas: o robô nunca vende além disto."""
        preso = sum((o.quantidade - o.executada for o in
                     (self.ex.ordem(n.ordem) for n in self.niveis.values() if n.ordem and n.lado == "SELL")), Decimal(0))
        return self.base_robo - self.parada - preso

    def _fechar(self, k: int):
        """Fase 1: libera o degrau executado e devolve o que a oposta precisa saber."""
        n = self.niveis[k]
        dados = (k, n.lado, n.ciclo, n.acum_quote, n.acum_base)
        self._atualizar_ordem(n.ordem, "EXECUTADA")
        n.ordem = n.lado = None
        if dados[2]:
            self.ciclos += 1
        self._evento("informativo", "ordem_executada", f"{dados[1]} no degrau {k}")
        return dados

    def _abrir_oposta(self, k: int, lado: str, ciclo: bool, usdt: Decimal, base: Decimal, em: int | None = None) -> None:
        """Fase 2: cria a ordem oposta, dimensionada pelas execuções reais (ou fixa, no modo de tamanho fixo)."""
        oposto = "BUY" if lado == "SELL" else "SELL"
        alvo = self._degrau_livre(em if em is not None else k - 1 if oposto == "BUY" else k + 1, oposto)
        if alvo is None:
            self._evento("importante", "ordem_sem_degrau", f"Sem degrau livre para a ordem de {oposto} sem prejuízo; o valor fica na carteira.")
            return
        if oposto == "BUY":  # recompra gastando todo o USDT recebido
            qtd = _passo(usdt / self._preco(alvo, "BUY"), self.r.passo_qtd, ROUND_FLOOR)
        else:                  # revende só o necessário para recuperar o USDT gasto
            taxa = self.ex.taxa(self.simbolo)
            qtd = _passo(usdt / (self._preco(alvo, "SELL") * (1 - taxa)), self.r.passo_qtd, ROUND_FLOOR)
            qtd = min(qtd, _passo(base, self.r.passo_qtd, ROUND_FLOOR))
        self._colocar(alvo, oposto, qtd, not ciclo)

    def _degrau_livre(self, alvo: int, lado: str) -> int | None:
        """Se o degrau certo estiver ocupado, o livre mais próximo do lado que não dá prejuízo (compra abaixo,
        venda acima). Nunca o outro lado."""
        livres = range(-self.passos, alvo + 1) if lado == "BUY" else range(alvo, self.passos + 1)
        return next((k for k in (reversed(livres) if lado == "BUY" else livres)
                     if not (self.niveis[k].ordem or self.niveis[k].pend)), None)

    def ao_preco(self, preco: Decimal) -> None:
        if self.estado != OPERANDO:
            return
        if preco <= self.sl:
            self._stop_loss(preco)
            return
        if preco >= self.sg:
            self._stop_gain(preco)
            return
        self._avisar_alta_forte(preco)
        for k, n in self.niveis.items():   # tenta de novo as pendentes (o portão em _colocar decide)
            if n.pend:
                p = n.pend
                self._colocar(k, p["lado"], Decimal(p["qtd"]), p["ciclo"])

    def tick(self, preco: Decimal, tempo_ms: int | None = None) -> None:
        """Passo completo na exchange simulada: move o preço, processa execuções, confere stops."""
        self.processar(self.ex.definir_preco(self.simbolo, preco, tempo_ms))
        self.ao_preco(preco)
        self._gravar()

    def _avisar_alta_forte(self, preco: Decimal) -> None:
        """Avisa UMA vez por operação: todas as vendas já executaram e o grid está atrás de só segurar."""
        if self.alerta_alta:
            return
        tem_venda = any(n.lado == "SELL" or (n.pend and n.pend["lado"] == "SELL") for n in self.niveis.values())
        lucro = self.lucro_em_moeda(preco)
        if not tem_venda and lucro < 0:
            self.alerta_alta = True
            self._evento("importante", "alta_forte",
                         f"Alta forte: o grid vendeu toda a moeda e está {abs(lucro):.6f} {self.r.moeda_base} "
                         f"atrás de só segurar. Considere o modo SPQVJ.")

    def _stop_loss(self, preco: Decimal) -> None:
        """Não vende nada: cancela as ordens, pausa e espera a decisão do usuário (plano 8.7)."""
        self._cancelar_todas()
        self._expirar_proposta()
        self.estado = PAUSADO_SL
        self._evento("critico", "stop_loss", f"{self.simbolo} tocou o Stop-Loss ({self.sl}). Operação pausada.")

    # ---------- Stop-Gain e decisões do usuário ----------
    def _stop_gain(self, preco: Decimal) -> None:
        """Encerra, cancela ordens e relata o resultado. Só vende o LUCRO se o botão estiver ligado e for positivo."""
        self._cancelar_todas()
        self._expirar_proposta()
        self.estado = ENCERRADO_SG
        lucro, total = self.lucro_em_moeda(preco), self.lucro_total_em_moeda(preco)
        # Regra DECIDIDA: só converte se a operação E o total acumulado estiverem positivos, e no máximo o menor dos
        # dois. Robô pausado não vende nem compra (decisão do usuário): a venda fica para "Vender mesmo assim".
        bloqueio, qtd = None, Decimal(0)
        if self.converter_lucro:
            motivo = ("robô pausado" if self.pausado else
                      None if lucro > 0 and total > 0 else "operação e total acumulado precisam estar positivos")
            if motivo:
                bloqueio = {"motivo": motivo, "lucro_operacao": lucro, "lucro_total": total}
            else:
                qtd = _passo(min(lucro, total, self._a_vender()), self.r.passo_qtd, ROUND_FLOOR)
        self.resultado_sg = {"preco": preco, "lucro_em_moeda": lucro, "lucro_total_em_moeda": total,
                             "lucro_vendido": Decimal(0), "conversao_bloqueada": bloqueio}
        msg = (f"Stop-Gain tocado. Lucro em {self.r.moeda_base} vs só segurar: operação {lucro:+.6f}, "
               f"total acumulado {total:+.6f}.")
        if bloqueio:
            msg += f" Conversão para USDT bloqueada ({bloqueio['motivo']}); veja o app."
        if lucro < 0 or total < 0:
            msg += " O grid ficou atrás de só segurar; em altas fortes considere o modo SPQVJ."
        self._evento("importante", "stop_gain", msg)     # antes de vender: a venda salva o estado, já com o aviso
        if qtd >= self.r.qtd_minima:
            try:
                self._mercado("SELL", qtd)
                self.resultado_sg["lucro_vendido"] = qtd
            except SemResposta:
                self._evento("critico", "conversao_falhou", "A venda do lucro ficou sem confirmação; estou conferindo na Binance.")
            except ErroOrdem as e:
                self._evento("critico", "conversao_falhou", f"A venda do lucro não saiu: {e}")

    def opcao_vender_mesmo_assim(self) -> dict:
        """Quando a conversão foi bloqueada: dá para vender o número positivo (limitado à moeda desta operação)?"""
        b = (self.resultado_sg or {}).get("conversao_bloqueada")
        if self.estado != ENCERRADO_SG or not b:
            return {"viavel": False, "qtd": Decimal(0)}
        menor, maior = sorted((b["lucro_operacao"], b["lucro_total"]))
        positivo = menor if menor > 0 else maior      # os dois positivos (robô estava pausado): vende o menor
        qtd = _passo(min(positivo, self._a_vender()), self.r.passo_qtd, ROUND_FLOOR) if positivo > 0 else Decimal(0)   # D-037
        return {"viavel": qtd >= self.r.qtd_minima, "qtd": qtd, **b}

    def vender_mesmo_assim(self, confirmado: bool = False) -> None:
        """Só pelo caminho de comandos, com confirmação do usuário. O robô nunca faz isto sozinho."""
        o = self.opcao_vender_mesmo_assim()
        if not confirmado or not o["viavel"]:
            raise ErroOrdem("Venda não confirmada ou sem lucro positivo para vender.")
        bloqueio = self.resultado_sg["conversao_bloqueada"]
        self.resultado_sg["conversao_bloqueada"] = None       # sai ANTES: o envio salva o estado sem a oferta
        try:
            self._mercado("SELL", o["qtd"])
        except SemResposta:
            raise
        except ErroOrdem:                                     # recusa clara: nada foi vendido, a oferta volta
            self.resultado_sg["conversao_bloqueada"] = bloqueio
            raise
        self.resultado_sg["lucro_vendido"] = o["qtd"]
        self._evento("informativo", "vendeu_mesmo_assim", f"Vendido {o['qtd']} {self.r.moeda_base} a pedido do usuário.")

    def _mercado(self, lado: str, qtd: Decimal) -> None:
        cid = self.ex.reservar_mercado(self.simbolo, qtd)
        if cid and self.con is not None:
            self.salvar()      # se cair depois de enviar, ao voltar o robô sabe que há um pedido para conferir
        e = self.ex.ordem_a_mercado(self.simbolo, lado, qtd, cid=cid)
        self._registrar_mercado(e)
        self._mover(e)
        self._evento("informativo", "ordem_a_mercado", f"{lado} {qtd} a mercado")

    def _a_vender(self) -> Decimal:
        """O que "Vender" (depois do Stop-Loss) vende: a moeda desta operação, não a que já estava parada."""
        return _passo(max(self.base_robo - self.parada, Decimal(0)), self.r.passo_qtd, ROUND_FLOOR)

    def opcoes_decisao(self, preco: Decimal) -> list[dict]:
        """Dados do cartão de decisão (pós-SG ou SL): custo e moeda resultante de cada saída.
        Recompra usa SÓ o USDT gerado pelas vendas do robô, nunca o reservado original."""
        taxa, passo = self.ex.taxa(self.simbolo), self.r.passo_qtd
        gerado = max(self.quote_robo - self.quote_total0, Decimal(0))
        q_mercado = _passo(gerado / preco, passo, ROUND_FLOOR)
        p_lim = _passo(preco, self.r.passo_preco, ROUND_FLOOR) - self.r.passo_preco
        q_limite = _passo(gerado / p_lim, passo, ROUND_FLOOR)
        ops = [{"id": "manter", "custo_moeda": Decimal(0), "moeda_resultante": self.base_robo},
               {"id": "recomprar_mercado", "custo_moeda": q_mercado * taxa, "viavel": q_mercado >= self.r.qtd_minima,
                "moeda_resultante": self.base_robo + q_mercado * (1 - taxa)},
               {"id": "recomprar_limite", "custo_moeda": q_limite * taxa,
                "moeda_resultante": self.base_robo + q_limite * (1 - taxa), "preco": p_lim,
                "viavel": q_limite >= self.r.qtd_minima,
                "obs": "pode não executar"},
               {"id": "reiniciar", "custo_moeda": Decimal(0), "moeda_resultante": self.base_robo,
                "viavel": self._cabe_reiniciar(preco)}]
        if self.estado == PAUSADO_SL:
            v = self._a_vender()
            ops.insert(1, {"id": "vender", "custo_moeda": v * taxa, "moeda_resultante": self.base_robo - v,
                           "usdt_resultante": self.quote_robo + v * preco * (1 - taxa)})
        return ops

    def _plano_reinicio(self, preco: Decimal) -> Decimal:
        """Quanta moeda a nova grade pode usar: o menor entre a moeda que o robô tem e a que o USDT dele paga.
        A moeda que sobrar fica parada na carteira. Devolve 0 se não der para montar a grade."""
        p0 = _passo(preco, self.r.passo_preco, ROUND_FLOOR)
        precos = [_passo(p0 * (1 + self.espaco) ** -i, self.r.passo_preco, ROUND_FLOOR) for i in range(1, self.passos + 1)]
        q = min(_passo(max(self.base_robo - self.parada, Decimal(0)) / self.passos, self.r.passo_qtd, ROUND_FLOOR),
                _passo(self.quote_robo / sum(precos), self.r.passo_qtd, ROUND_FLOOR))
        ok = q >= self.r.qtd_minima and all(p * q >= self.r.valor_minimo for p in precos) \
            and p0 * (1 + self.espaco) * q >= self.r.valor_minimo
        return q * self.passos if ok else Decimal(0)

    def _cabe_reiniciar(self, preco: Decimal) -> bool:
        return self._plano_reinicio(preco) > 0

    def decidir(self, opcao: str, preco: Decimal, confirmado: bool = False) -> None:
        """Executa a escolha do usuário após PAUSADO_SL ou ENCERRADO_SG. Nada roda sem confirmação."""
        if not confirmado:
            raise ErroOrdem("Ação precisa da confirmação do usuário.")
        if not (self.estado in (PAUSADO_SL, ENCERRADO_SG) or (self.estado == PARADO and self.niveis)):
            raise ErroOrdem("Não há decisão pendente.")
        origem = self.estado
        gerado = max(self.quote_robo - self.quote_total0, Decimal(0))
        if opcao == "manter":
            pass
        elif opcao == "vender" and origem == PAUSADO_SL:
            self._mercado("SELL", self._a_vender())
        elif opcao == "recomprar_mercado":
            if self.ordem_avulsa:
                raise ErroOrdem("Há uma recompra limite aberta: cancele antes.")
            self._mercado("BUY", _passo(gerado / preco, self.r.passo_qtd, ROUND_FLOOR))
        elif opcao == "recomprar_limite":
            if self.ordem_avulsa:
                raise ErroOrdem("Já existe uma recompra limite aberta.")
            p = _passo(preco, self.r.passo_preco, ROUND_FLOOR) - self.r.passo_preco
            # Fica fora da grade: a tela mostra e cancela (comando cancelar_recompra).
            o = self.ex.criar_ordem(self.simbolo, "BUY", p, _passo(gerado / p, self.r.passo_qtd, ROUND_FLOOR),
                                    estrategia=self.estrategia, degrau=0)
            self.ordem_avulsa = o.id
            self._registrar_ordem(o)
        elif opcao == "reiniciar":
            if self.ordem_avulsa:
                self.cancelar_recompra()
            plano = self._plano_reinicio(preco)
            if plano == 0:
                raise ErroOrdem("Moeda ou USDT do robô insuficientes para uma nova grade.")
            antes = (self.qtd_total, self.usdt_reservado)
            self.qtd_total, self.usdt_reservado, self.estado = plano, self.quote_robo, PARADO
            try:
                self.iniciar(preco, reinicio=True, manter_parada=True)
            except ErroOrdem:
                self.qtd_total, self.usdt_reservado = antes   # não deu: continua esperando a decisão
                self.estado = origem
                raise
            return
        else:
            raise ErroOrdem(f"Opção inválida: {opcao}")
        self.estado = PARADO
        self._evento("informativo", "decisao", f"{opcao} (depois de {origem})")
        self._gravar()

    # ---------- métricas (tudo em moeda) ----------
    def patrimonio_em_moeda(self, preco: Decimal) -> Decimal:
        """Moeda + USDT convertido na moeda ao preço dado."""
        return self.base_robo + self.quote_robo / preco

    def lucro_em_moeda(self, preco: Decimal) -> Decimal:
        """Patrimônio final − inicial, em moeda (pode ser negativo). É o mesmo que 'ganho vs só segurar'."""
        return self.patrimonio_em_moeda(preco) - (self.base0 + self.quote0 / preco)

    def ciclos_total(self) -> int:
        return self.hist["ciclos"] + self.ciclos

    def taxas_total(self) -> dict:
        t = dict(self.hist["taxas"])
        for m, v in self.taxas.items():
            t[m] = t.get(m, Decimal(0)) + v
        return t

    def lucro_total_em_moeda(self, preco: Decimal) -> Decimal:
        """Desde a PRIMEIRA operação: patrimônio − o que teria só segurando o capital inicial."""
        return self.patrimonio_em_moeda(preco) - (self.base_total0 + self.quote_total0 / preco)

    def resumo(self, preco: Decimal) -> dict:
        """Operação atual e total acumulado lado a lado (a tela mostra os dois)."""
        return {"operacao_atual": {"ciclos": self.ciclos, "taxas": dict(self.taxas),
                                   "lucro_em_moeda": self.lucro_em_moeda(preco)},
                "total": {"operacoes": self.hist["operacoes"] + 1, "ciclos": self.ciclos_total(),
                          "taxas": self.taxas_total(), "lucro_em_moeda": self.lucro_total_em_moeda(preco)}}

    def invariante_ok(self) -> bool:
        ocupados = sum(1 for n in self.niveis.values() if n.ordem or n.pend)
        return ocupados == 2 * self.passos and len(self.ex.ordens_abertas(self.simbolo)) <= 2 * self.passos

    # ---------- banco ----------
    def _gravar(self):
        """Fim de um passo completo: grava estado, execuções e avisos JUNTOS (e libera o banco para os outros).
        Nunca chamar no meio de uma conta: um pedaço salvo sem o resto é pior que nada salvo."""
        if self.con is not None:
            self.salvar()

    def _evento(self, nivel, tipo, msg, acao=None, dados=None) -> int | None:
        """Grava o aviso (a fila de saída dos canais). Devolve o id do evento."""
        if self.con is None:
            return None
        cur = self.con.execute(
            "INSERT INTO events (tempo_ms, nivel, tipo, mensagem, acao, acao_dados, acao_estado, operacao) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (int(time.time() * 1000), nivel, tipo, msg, acao, json.dumps(dados, default=str) if dados else None,
             "pendente" if acao else None, self.operacao_id))
        return cur.lastrowid

    def _registrar_ordem(self, o, degrau=...):
        if self.con is not None:
            self.con.execute(
                "INSERT INTO orders (id_externo, simbolo, lado, preco, quantidade, status, estrategia, degrau, criado_em)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (o.id, o.simbolo, o.lado, str(o.preco), str(o.quantidade), o.status, o.estrategia, o.degrau if degrau is ... else degrau,
                 int(time.time() * 1000)))

    def _registrar_mercado(self, e):
        """Ordem a mercado também entra no histórico (ordem + execução)."""
        if self.con is not None:
            self.con.execute(
                "INSERT INTO orders (id_externo, simbolo, lado, preco, quantidade, status, estrategia, degrau, criado_em)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (e.ordem_id, self.simbolo, e.lado, str(e.preco), str(e.quantidade), "EXECUTADA", self.estrategia, None, e.tempo_ms))
            self._registrar_fill(e)

    def _atualizar_ordem(self, ordem_id, status):
        if self.con is not None:
            self.con.execute("UPDATE orders SET status=? WHERE id_externo=?", (status, ordem_id))

    def _registrar_fill(self, e):
        if self.con is not None:
            linha = self.con.execute("SELECT id, quantidade FROM orders WHERE id_externo=?", (e.ordem_id,)).fetchone()
            if linha:
                self.con.execute("INSERT INTO fills (order_id, preco, quantidade, taxa, moeda_taxa, executado_em)"
                                 " VALUES (?,?,?,?,?,?)",
                                 (linha[0], str(e.preco), str(e.quantidade), str(e.taxa), e.moeda_taxa, e.tempo_ms))
                feito = self.con.execute("SELECT quantidade FROM fills WHERE order_id=?", (linha[0],)).fetchall()
                if sum(Decimal(f[0]) for f in feito) >= Decimal(linha[1]):     # completa, por qualquer caminho
                    self.con.execute("UPDATE orders SET status='EXECUTADA' WHERE id=?", (linha[0],))

    def salvar(self, depois=None) -> None:
        """Grava carteira simulada + estado do robô na MESMA transação (nunca ficam fora de sincronia)."""
        dados = {"p0": self.p0, "sl": self.sl, "sg": self.sg, "espaco": self.espaco, "passos": self.passos,
                 "qtd_total": self.qtd_total, "ciclos": self.ciclos, "ordem_avulsa": self.ordem_avulsa, "pausado": self.pausado, "hist": self.hist, "alerta_alta": self.alerta_alta, "ultima_vela_ms": self.ultima_vela_ms,
                 "base_total0": self.base_total0, "quote_total0": self.quote_total0,
                 "usdt_reservado": self.usdt_reservado, "base_robo": self.base_robo,
                 "resultado_sg": self.resultado_sg, "parada": self.parada, "fill_ini": self.fill_ini, "quote_robo": self.quote_robo, "base0": self.base0, "quote0": self.quote0, "taxas": self.taxas,
                 "niveis": {k: n.para_dict() for k, n in self.niveis.items()}, **self._extra()}
        with self.con:
            if hasattr(self.ex, "salvar"):
                self.ex.salvar(self.con, commit=False)
            self.con.execute(
                "INSERT OR REPLACE INTO bot_state VALUES (1,?,?,?,?,?,?)",
                (self.estado, self.estrategia, self.simbolo, str(self.p0),
                 json.dumps(dados, default=str), int(time.time() * 1000)))
            if depois:
                depois(self.con)   # ex.: marcar comandos como aplicados na MESMA transação

    @classmethod
    def restaurar(cls, ex, con, simbolo, **kw):
        """Reconstrói o robô a partir do banco; None se nunca operou."""
        l = con.execute("SELECT * FROM bot_state WHERE id=1").fetchone()
        if l is None:
            return None
        d = json.loads(l["dados_json"])
        g = cls(ex, simbolo, Decimal(d["qtd_total"]), Decimal(d["usdt_reservado"]), Decimal(d["espaco"]), d["passos"], con=con, **kw)
        g.estado, g.p0, g.sl, g.sg = l["estado"], Decimal(d["p0"]), Decimal(d["sl"]), Decimal(d["sg"])
        g.ciclos, g.ordem_avulsa, g.alerta_alta = d["ciclos"], d.get("ordem_avulsa"), d.get("alerta_alta", False)
        g.ultima_vela_ms, g.pausado = d.get("ultima_vela_ms", 0), d.get("pausado", False)
        g._restaurar_extra(d)
        g.resultado_sg = _ler_resultado_sg(d.get("resultado_sg"))
        g.fill_ini, g.parada = d.get("fill_ini", 0), Decimal(d.get("parada", 0))
        g.hist = {"ciclos": d["hist"]["ciclos"], "operacoes": d["hist"]["operacoes"],
                  "taxas": {k: Decimal(v) for k, v in d["hist"]["taxas"].items()}}
        g.base_total0, g.quote_total0 = Decimal(d["base_total0"]), Decimal(d["quote_total0"])
        g.base_robo, g.quote_robo, g.base0, g.quote0 = (Decimal(d[k]) for k in ("base_robo", "quote_robo", "base0", "quote0"))
        g.taxas = {k: Decimal(v) for k, v in d["taxas"].items()}
        g.niveis = {int(k): Nivel.de_dict(v) for k, v in d["niveis"].items()}
        return g
