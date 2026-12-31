"""Estratégia SPQVJ ("Só Paro Quando Ver Jesus"), para alta constante (plano 8.5).
- Só 2 compras reais (-1 e -2) abaixo de P0; nenhuma venda. A moeda do robô fica parada, subindo com o mercado.
- Ordem-fantasma acima (só no sistema): ao ser tocada, as compras são canceladas e recriadas mais acima (nunca duplica).
- Preço toca a compra -2: o modo acaba e o robô vira Conservador no preço atual (novo P0), sem zerar o acumulado.
- Neste modo não há SL nem SG: quem protege é o gatilho do -2. Se o -1 executar, a compra fica (queda pequena).
Depois da troca, o objeto é um Conservador comum (modo == "conservador"; as ordens passam a ser gravadas como tal)."""
from decimal import Decimal, ROUND_FLOOR

from backend.exchange.base import ErroOrdem
from backend.strategies.grid_base import GridBase, OPERANDO, PARADO, _passo

SEM_LIMITE = Decimal(10) ** 12


class Spqvj(GridBase):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.modo = "spqvj"                   # "spqvj" -> "conservador" (para sempre, nesta operação)
        self.q_compra = Decimal(0)
        self.troca_pendente = False           # o -2 foi tocado mas a troca ainda não pôde ser feita

    @property
    def estrategia(self) -> str:
        return self.modo

    # ---------- ganchos do motor ----------
    def _n_compras(self) -> int:
        return 2 if self.modo == "spqvj" else self.passos

    def _montar_grade(self, q: Decimal) -> None:
        if self.modo != "spqvj":
            return super()._montar_grade(q)
        self.sl, self.sg, self.q_compra = Decimal(0), SEM_LIMITE, q   # sem SL/SG neste modo
        for i in (1, 2):
            self._pendente(-i, "BUY", q)

    def _novo_inicio(self) -> None:
        self.troca_pendente = False

    def _extra(self) -> dict:
        return {"modo": self.modo, "q_compra": self.q_compra, "troca_pendente": self.troca_pendente}

    def _restaurar_extra(self, d: dict) -> None:
        self.modo, self.troca_pendente = d.get("modo", "spqvj"), d.get("troca_pendente", False)
        self.q_compra = Decimal(d.get("q_compra", 0))

    def _abrir_oposta(self, *a) -> None:
        if self.modo != "spqvj":              # SPQVJ nunca vende: a compra executada fica na carteira
            super()._abrir_oposta(*a)

    def invariante_ok(self) -> bool:
        if self.modo != "spqvj":
            return super().invariante_ok()
        return sum(1 for n in self.niveis.values() if n.ordem or n.pend) <= 2 \
            and len(self.ex.ordens_abertas(self.simbolo)) <= 2

    # ---------- movimento do preço ----------
    def ao_preco(self, preco: Decimal) -> None:
        if self.modo != "spqvj":
            return super().ao_preco(preco)
        if self.estado != OPERANDO:
            return
        if self.troca_pendente or preco <= self._preco(-2, "BUY"):
            self._voltar_conservador(preco)
            return
        if preco >= self._preco(1, "SELL"):   # ordem-fantasma tocada
            self._reposicionar(preco)
        for k, n in self.niveis.items():      # compras que não puderam ser criadas (pausa/dados velhos/saldo)
            if n.pend and self.modo == "spqvj":
                p = n.pend
                self._colocar(k, p["lado"], Decimal(p["qtd"]), p["ciclo"])

    def _cancelar_confirmando(self) -> bool:
        """Cancela as compras abertas e CONFIRMA. Se alguma não puder ser cancelada (já executou), devolve False
        e nada novo é criado agora (o processar() cuida da execução; nunca fica ordem duplicada)."""
        for n in self.niveis.values():
            if n.ordem:
                feita = {"lado": n.lado, "qtd": str(self.ex.ordem(n.ordem).quantidade), "ciclo": n.ciclo}
                try:
                    self.ex.cancelar_ordem(n.ordem)
                except ErroOrdem:
                    return False
                if self.ex.ordem(n.ordem).status != "CANCELADA":
                    return False
                self._atualizar_ordem(n.ordem, "CANCELADA")
                n.ordem, n.lado, n.pend = None, None, feita   # se a outra falhar, esta volta
        for n in self.niveis.values():
            n.pend = None
        self.processar(self.ex.drenar())
        return True

    def _reposicionar(self, preco: Decimal) -> None:
        k = 1
        while preco >= self._preco(k + 1, "SELL"):   # salto grande: sobe vários degraus de uma vez
            k += 1
        if not self._cancelar_confirmando():
            return
        antigo = self.p0
        self.p0 = _passo(self.p0 * (1 + self.espaco) ** k, self.r.passo_preco, ROUND_FLOOR)
        for i in (1, 2):
            self._colocar(-i, "BUY", self.q_compra, False)
        self._evento("informativo", "spqvj_reposicionou",
                     f"SPQVJ subiu as compras: P0 {antigo} → {self.p0} (compras em {self._preco(-1, 'BUY')} e {self._preco(-2, 'BUY')}).")

    def _voltar_conservador(self, preco: Decimal) -> None:
        """Compra -2 tocada: cancela tudo, vira Conservador no preço atual e preserva o acumulado (reinicio=True)."""
        if not self._cancelar_confirmando():
            self.troca_pendente = True
            return
        plano = self._plano_reinicio(preco)
        self.troca_pendente = False
        if plano == 0:                        # sem moeda/USDT para montar a grade: espera a decisão do usuário
            self.modo, self.estado = "conservador", PARADO
            self._evento("critico", "spqvj_sem_saldo",
                         "O preço tocou a compra -2, mas o robô não tem moeda/USDT para a grade Conservadora. "
                         "A operação parou: inicie uma nova quando quiser.")
            return
        antes = (self.qtd_total, self.usdt_reservado)
        self.modo = "conservador"
        self.qtd_total, self.usdt_reservado, self.estado = plano, self.quote_robo, PARADO
        try:
            self.iniciar(preco, reinicio=True, manter_parada=True)
        except ErroOrdem:                     # ex.: dados de mercado velhos: tenta de novo no próximo preço
            self.modo, self.estado = "spqvj", OPERANDO
            self.qtd_total, self.usdt_reservado = antes
            self.troca_pendente = True
            return
        self._evento("importante", "spqvj_para_conservador",
                     f"O preço tocou a compra -2: SPQVJ encerrado. Grade Conservadora montada em {self.p0} "
                     f"(acumulado mantido).")
