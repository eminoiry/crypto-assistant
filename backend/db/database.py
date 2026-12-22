"""SQLite simples. Quantias/preços/taxas são Decimal guardados como TEXT (sem erro de float).
Datas = milissegundos UTC (padrão da Binance). Versão do esquema em PRAGMA user_version."""
import os
import sqlite3
from decimal import Decimal

# Cada item é uma migração; a posição + 1 é a versão. Nunca edite antigas, só acrescente.
MIGRACOES = [
    """
    CREATE TABLE settings (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
    CREATE TABLE bot_state (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        estado TEXT NOT NULL,        -- PARADO, INICIANDO, OPERANDO, ...
        estrategia TEXT,
        simbolo TEXT,
        ponto_zero TEXT,
        dados_json TEXT,
        atualizado_em INTEGER NOT NULL
    );
    CREATE TABLE orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_externo TEXT,
        simbolo TEXT NOT NULL,
        lado TEXT NOT NULL,          -- BUY / SELL
        preco TEXT NOT NULL,
        quantidade TEXT NOT NULL,
        status TEXT NOT NULL,
        estrategia TEXT,
        degrau INTEGER,
        criado_em INTEGER NOT NULL
    );
    CREATE TABLE fills (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL REFERENCES orders(id),
        preco TEXT NOT NULL,
        quantidade TEXT NOT NULL,
        taxa TEXT NOT NULL,
        moeda_taxa TEXT NOT NULL,
        executado_em INTEGER NOT NULL
    );
    """,
    # v2: velas (Fase 3)
    """
    CREATE TABLE candles (
        simbolo TEXT NOT NULL,
        intervalo TEXT NOT NULL,
        abertura_ms INTEGER NOT NULL,
        abertura TEXT NOT NULL, maxima TEXT NOT NULL, minima TEXT NOT NULL,
        fechamento TEXT NOT NULL, volume TEXT NOT NULL,
        fechada INTEGER NOT NULL,
        PRIMARY KEY (simbolo, intervalo, abertura_ms)
    );
    """,
    # v3: eventos do robô (a entrega ao usuário é a camada de notificações, fase 5)
    """
    CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tempo_ms INTEGER NOT NULL,
        nivel TEXT NOT NULL,        -- critico, importante, informativo
        tipo TEXT NOT NULL,
        mensagem TEXT NOT NULL
    );
    """,
    # v4: central de avisos (fila de saída por canal) e comandos vindos do app/Telegram
    """
    ALTER TABLE events ADD COLUMN lida INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE events ADD COLUMN telegram_estado TEXT;        -- NULL=não roteado, pendente, enviada, falhou, ignorada
    ALTER TABLE events ADD COLUMN tentativas INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE events ADD COLUMN acao TEXT;                   -- ex.: aprovar_sg
    ALTER TABLE events ADD COLUMN acao_dados TEXT;
    ALTER TABLE events ADD COLUMN acao_estado TEXT;            -- pendente, aprovada, recusada, expirada
    ALTER TABLE events ADD COLUMN operacao INTEGER;
    CREATE TABLE comandos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tempo_ms INTEGER NOT NULL,
        tipo TEXT NOT NULL,        -- pausar, retomar, aprovar_sg, recusar_sg, decidir, vender_mesmo_assim
        dados TEXT,
        origem TEXT NOT NULL,      -- app ou telegram
        evento_id INTEGER,
        operacao INTEGER,
        aplicado_ms INTEGER,
        resultado TEXT
    );
    """,
    # v5: curva do ganho em moeda (uma amostra por minuto enquanto há operação; a tela desenha a série)
    """
    CREATE TABLE serie_ganho (
        tempo_ms INTEGER PRIMARY KEY,
        ganho TEXT NOT NULL,
        preco TEXT NOT NULL
    );
    """,
    # v6: relatórios de cenário (Fase 9)
    """
    CREATE TABLE cenarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        gerado_ms INTEGER NOT NULL,
        conteudo TEXT NOT NULL
    );
    """,
]


def conectar(caminho: str) -> sqlite3.Connection:
    if caminho != ":memory:":
        os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    con = sqlite3.connect(caminho, timeout=30, check_same_thread=False)   # a API abre e fecha em threads diferentes (uso sequencial); espera até 30 s por outra gravação (disco lento)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")  # robô e API compartilham o arquivo
    con.execute("PRAGMA foreign_keys=ON")
    return con


def iniciar(con: sqlite3.Connection) -> None:
    """Aplica migrações pendentes. Pode rodar várias vezes sem problema."""
    versao = con.execute("PRAGMA user_version").fetchone()[0]
    for i in range(versao, len(MIGRACOES)):
        # Migração + versão na mesma transação: ou aplica tudo ou nada.
        con.executescript(f"BEGIN; {MIGRACOES[i]} PRAGMA user_version = {i + 1}; COMMIT;")


def para_decimal(texto: str) -> Decimal:
    return Decimal(texto)
