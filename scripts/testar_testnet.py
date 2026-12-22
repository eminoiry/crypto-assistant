"""Teste ponta a ponta na Binance **Testnet** (dinheiro fictício). Precisa das chaves da Testnet no .env.
Uso: python scripts/testar_testnet.py   (lê taxas e saldo, cria e cancela uma ordem distante, faz uma compra e uma venda mínimas)"""
import os
import sys
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.config import carregar
from backend.exchange import binance

cfg = carregar()
if not (cfg.binance_key and cfg.binance_secret):
    sys.exit("Preencha BINANCE_API_KEY e BINANCE_API_SECRET (da Testnet) no .env.")
api = binance.Api(cfg.binance_key, cfg.binance_secret)
S = "BTCUSDT"
binance.PREFIXO = "teste-"        # para não mexer nas ordens de um robô que esteja rodando
try:
    r = binance.ler_regras(api, S)
    ex = binance.BinanceExchange(r, api)
    ex.conectar()
    c = api("GET", "/api/v3/account/commission", symbol=S)
    print(f"Regras: passo de preço {r.passo_preco}, passo de quantidade {r.passo_qtd}, valor mínimo {r.valor_minimo}")
    print(f"Taxa lida da conta: {ex.taxa(S) * 100}% por negócio | desconto em BNB: {c.get('discount')}")
    print(f"Saldo: {ex.saldo('BTC')} BTC, {ex.saldo('USDT')} USDT")

    preco = D(api("GET", "/api/v3/ticker/price", assinado=False, symbol=S)["price"])
    ex.definir_preco(S, preco)
    qtd = (r.valor_minimo * 4 / preco).quantize(r.passo_qtd, ROUND_CEILING)
    longe = (preco * D("0.9") / r.passo_preco).to_integral_value(ROUND_FLOOR) * r.passo_preco
    o = ex.criar_ordem(S, "BUY", longe, qtd)
    ex.aplicar(ex.buscar(), {o.id})
    print(f"Ordem limite criada e vista como {ex.ordem(o.id).status}")
    ex.cancelar_ordem(o.id)
    assert ex._consultar(o.id)["status"] == "CANCELED"
    print(f"Ordem cancelada: {ex.ordem(o.id).status}")

    for lado in ("BUY", "SELL"):
        e = ex.ordem_a_mercado(S, lado, qtd)
        print(f"Mercado {lado}: {e.quantidade} a {e.preco:.2f}, taxa {e.taxa} {e.moeda_taxa}")
    ex.aplicar(ex.buscar(), set())
    assert not ex.drenar(), "ordem a mercado contada duas vezes"
    assert not ex.problemas, ex.problemas
    print("Tudo certo na Testnet.")
except binance.ErroOrdem as e:
    sys.exit(f"Falhou: {e}")
