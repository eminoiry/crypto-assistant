"""Fábrica: nome gravado no banco -> classe. Depois da troca SPQVJ -> Conservador, o nome gravado é "conservador"
e a classe Conservador restaura o robô normalmente."""
from backend.strategies.agressivo import Agressivo
from backend.strategies.conservador import Conservador
from backend.strategies.spqvj import Spqvj

ESTRATEGIAS = {"conservador": Conservador, "agressivo": Agressivo, "spqvj": Spqvj}
