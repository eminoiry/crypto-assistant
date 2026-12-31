"""Estratégia Conservadora: SL e SG fixos durante toda a operação (preservar moeda)."""
from backend.strategies.grid_base import GridBase


class Conservador(GridBase):
    estrategia = "conservador"
