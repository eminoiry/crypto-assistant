"""Estratégia Agressiva: o SL sobe um degrau a cada marco de ganho (nunca desce) e o SG só sobe
se o usuário aprovar. Quem PROPÕE a subida é `backend/analysis/cenario.py` (notícias + correlação BTC x ETH)."""
import json
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from backend.strategies.grid_base import OPERANDO, GridBase, _passo


class Agressivo(GridBase):
    estrategia = "agressivo"

    def _novo_inicio(self) -> None:
        self.marco = 0                      # maior degrau acima de P0 já alcançado nesta operação
        if getattr(self, "proposta_sg", None):   # proposta de operação anterior não vale mais
            self._fechar_proposta("expirada")
        self.proposta_sg: dict | None = None

    def _extra(self) -> dict:
        return {"marco": self.marco, "proposta_sg": self.proposta_sg}

    def _restaurar_extra(self, d: dict) -> None:
        self.marco, self.proposta_sg = d.get("marco", 0), d.get("proposta_sg")
        if self.proposta_sg:
            self.proposta_sg["novo_sg"] = Decimal(self.proposta_sg["novo_sg"])

    def ao_preco(self, preco: Decimal) -> None:
        if self.estado == OPERANDO:
            self._subir_sl(preco)
        super().ao_preco(preco)

    def _subir_sl(self, preco: Decimal) -> None:
        """Cada marco novo (+1, +2, +3) sobe o SL um degrau. max() garante que nunca desce."""
        for k in range(self.marco + 1, self.passos + 1):
            if preco < self._preco(k, "SELL"):
                break
            self.marco = k
            novo = _passo(self.p0 * (1 + self.espaco) ** (k - self.passos - 1), self.r.passo_preco, ROUND_FLOOR)
            if novo > self.sl:
                self.sl = novo
                self._evento("informativo", "sl_subiu", f"Marco +{k} alcançado: Stop-Loss subiu para {novo}.")

    # ---- SG sobe só com aprovação ----
    def propor_subida_sg(self, motivo: str) -> int | None:
        """Pede ao usuário para subir o SG um degrau. Uma proposta por vez; o SG atual continua valendo até aprovar."""
        if self.estado != OPERANDO or self.proposta_sg:
            return None
        novo = _passo(self.sg * (1 + self.espaco), self.r.passo_preco, ROUND_CEILING)
        eid = self._evento("importante", "proposta_sg",
                           f"Posso subir o Stop-Gain de {self.sg} para {novo}? Motivo: {motivo}. Abra o app para aprovar ou recusar.",
                           acao="aprovar_sg", dados={"novo_sg": novo, "motivo": motivo})
        self.proposta_sg = {"evento_id": eid, "novo_sg": novo, "operacao": self.operacao_id}
        return eid

    def responder_proposta(self, evento_id: int, aprovar: bool, operacao: int, preco: Decimal) -> str:
        """Aplica a resposta do usuário se AINDA fizer sentido; devolve o resultado em texto."""
        p = self.proposta_sg
        if not p or p["evento_id"] != evento_id or p["operacao"] != operacao or operacao != self.operacao_id:
            return "rejeitado: proposta antiga ou de outra operação"
        if not aprovar:
            self._fechar_proposta("recusada")
            return "recusada"
        if self.estado != OPERANDO or p["novo_sg"] <= preco or p["novo_sg"] <= self.sg:
            self._fechar_proposta("expirada")
            self._evento("informativo", "proposta_sg_expirada", "A subida do Stop-Gain não vale mais (o preço já passou do novo valor ou a operação mudou).")
            return "rejeitado: proposta não vale mais"
        self.sg = p["novo_sg"]
        self._fechar_proposta("aprovada")
        self._evento("informativo", "sg_subiu", f"Stop-Gain subiu para {self.sg}.")
        return "aprovada"

    def _expirar_proposta(self) -> None:
        self._fechar_proposta("expirada")

    def _fechar_proposta(self, estado: str) -> None:
        if self.con is not None and self.proposta_sg:
            self.con.execute("UPDATE events SET acao_estado=? WHERE id=?", (estado, self.proposta_sg["evento_id"]))
        self.proposta_sg = None
