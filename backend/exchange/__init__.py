

def carregar(con, regras):
    """A corretora salva neste banco (simulada ou Testnet), só com o que está gravado: sem rede e sem chave."""
    from backend.exchange.binance import BinanceExchange
    from backend.exchange.paper import PaperExchange
    return BinanceExchange.carregar(con) if modo_do_banco(con) == "testnet" else PaperExchange.carregar(con, [regras])


def modo_do_banco(con) -> str:
    l = con.execute("SELECT valor FROM settings WHERE chave='modo'").fetchone()
    return l[0] if l else "paper"
