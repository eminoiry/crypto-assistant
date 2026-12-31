"""API interna (FastAPI), fina de propósito: LÊ avisos e INSERE comandos. Quem altera o robô é só o motor.
Escuta só em 127.0.0.1; na rede de casa só com APP_SENHA (D-040)."""
import base64
import json
import os
import secrets
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from backend.analysis import cenario
from backend.exchange import binance
from backend.market import feed
from backend.config import carregar
from backend.db import database
from backend.engine import comandos
from backend.notifications import central
from backend.api import grafico, leitura
from backend.engine.robo import TAXA_PAPER, ESPACO_MAX, carteira_paper
from backend.portfolio import painel

app = FastAPI(title="Assistente de Trading")
LOCAIS = ["127.0.0.1", "localhost"]
def _senha_certa(cabecalho: str, senha: str) -> bool:
    try:
        tipo, dado = cabecalho.split(" ", 1)
        recebida = base64.b64decode(dado).split(b":", 1)[1]      # o nome de usuário não importa
    except (ValueError, IndexError):
        return False
    return tipo.lower() == "basic" and secrets.compare_digest(recebida, senha.encode())


# Sem senha: só a própria máquina. Com APP_SENHA (D-040): abre na rede de casa e pede a senha em tudo.
# Nos dois casos recusa pedido que muda algo vindo de página de outro site (e, sem senha, outro nome de host).
@app.middleware("http")
async def so_desta_maquina(pedido: Request, seguir):
    senha = os.getenv("APP_SENHA", "")
    origem, host = pedido.headers.get("origin"), pedido.headers.get("host", "")
    if senha:
        if not _senha_certa(pedido.headers.get("authorization", ""), senha):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="Assistente", charset="UTF-8"'})
        outra = origem is not None and urlsplit(origem).netloc != host
    else:
        if urlsplit("//" + host).hostname not in LOCAIS:
            return PlainTextResponse("Invalid host header", status_code=400)
        outra = origem is not None and urlsplit(origem).hostname not in LOCAIS
    if pedido.method not in ("GET", "HEAD") and outra:
        return JSONResponse({"detail": "origem não permitida"}, status_code=403)
    return await seguir(pedido)
_cotacao = painel.Cotacao()   # cache compartilhado entre pedidos


def banco():
    con = database.conectar(carregar().db_path)
    database.iniciar(con)
    try:
        yield con
    finally:
        con.close()


@app.get("/health")
def health():
    return {"ok": True, "modo": carregar().trading_mode}


@app.get("/carteira")
def carteira(con=Depends(banco)):
    return painel.montar(con, _cotacao)


@app.get("/notificacoes")
def notificacoes(nao_lidas: bool = False, con=Depends(banco)):
    return central.listar(con, so_nao_lidas=nao_lidas)


class LidasAte(BaseModel):
    ate: int = Field(ge=1)


@app.post("/notificacoes/lidas")
def lidas(corpo: LidasAte, con=Depends(banco)):
    central.marcar_todas_lidas(con, corpo.ate)
    return {"ok": True}


@app.post("/notificacoes/{evento_id}/lida")
def lida(evento_id: int, con=Depends(banco)):
    central.marcar_lida(con, evento_id)
    return {"ok": True}


class Comando(BaseModel):
    tipo: str
    dados: dict | None = None
    evento_id: int | None = None
    operacao: int | None = None


@app.post("/comandos")
def comando(c: Comando, con=Depends(banco)):
    if c.tipo == "iniciar":
        raise HTTPException(422, "use /operacao/iniciar")
    try:
        return {"id": comandos.inserir(con, c.tipo, "app", c.dados, c.evento_id, c.operacao)}
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/comandos/{cid}")
def ver_comando(cid: int, con=Depends(banco)):
    l = con.execute("SELECT tipo, aplicado_ms, resultado FROM comandos WHERE id=?", (cid,)).fetchone()
    if not l:
        raise HTTPException(404, "comando não existe")
    return {"id": cid, "tipo": l["tipo"], "aplicado": l["aplicado_ms"] is not None, "resultado": l["resultado"],
            "ok": l["resultado"] in ("ok", "aprovada", "recusada")}   # proposta de SG responde com o próprio resultado


class Iniciar(BaseModel):
    """Pedido de nova operação. Erros voltam em 422 com o nome do campo (a tela mostra junto do campo)."""
    estrategia: Literal["conservador", "agressivo", "spqvj"]
    espaco: Decimal = Field(gt=0, le=ESPACO_MAX)
    qtd: Decimal = Field(gt=0)
    usdt_reservado: Decimal = Field(gt=0)
    simbolo: Literal["BTCUSDT"] = "BTCUSDT"

    @field_validator("espaco")
    @classmethod
    def cobre_taxas(cls, v):
        if v <= 2 * TAXA_PAPER:
            raise ValueError(f"o espaçamento precisa ser maior que as taxas de ida e volta ({str((2 * TAXA_PAPER * 100).normalize()).replace(".", ",")}%)")
        return v


@app.post("/operacao/iniciar")
def iniciar(p: Iniciar, con=Depends(banco)):
    return {"id": comandos.inserir(con, "iniciar", "app", json.loads(p.model_dump_json()))}


@app.get("/estado")
def estado(con=Depends(banco)):
    return leitura.estado(con, painel.montar(con, _cotacao))


@app.get("/historico")
def historico(lado: Literal["BUY", "SELL"] | None = None, limite: int = Query(default=100, ge=1, le=500), con=Depends(banco)):
    return leitura.historico(con, lado, limite)


@app.get("/curva")
def curva(con=Depends(banco)):
    return leitura.curva(con)


@app.get("/sugestao")
def sugestao(qtd: Decimal | None = Query(default=None, gt=0), usdt_pedido: Decimal | None = Query(default=None, gt=0),
             con=Depends(banco)):
    """Valores padrão seguros para a tela: espaçamento do .env, 60% do BTC livre (sem qtd) e USDT = qtd × preço."""
    base = painel.montar(con, _cotacao)["moedas"]
    livre = next((Decimal(m["livre"]) for m in base if m["moeda"] == "BTC"), None)
    if livre is None:
        livre = Decimal(carteira_paper(con)["BTC"])
    if qtd is None:
        usdt = next((Decimal(m["livre"]) for m in base if m["moeda"] == "USDT"), None)
        if usdt is None:
            usdt = Decimal(carteira_paper(con)["USDT"])
        qtd = leitura.sugestao_qtd(con, livre, usdt)
        robo = leitura.moeda_do_robo(con)            # já há carteira do robô: o padrão é o que ele tem (sem aporte)
        if robo is not None and robo >= Decimal("0.001"):
            qtd = robo.quantize(Decimal("0.001"), rounding=ROUND_FLOOR)
    v = leitura.sugestao_usdt(con, qtd) if qtd > 0 else None
    return {"qtd": str(qtd), "usdt_reservado": None if v is None else str(v), "espaco": carregar().grid_espaco, "espaco_spqvj": carregar().grid_espaco_spqvj,
            "aporte": leitura.aporte(con, qtd, usdt_pedido)}


@app.get("/velas")
def velas(intervalo: str = "15m", limite: int = Query(default=96, ge=20, le=500)):
    if intervalo not in grafico.INTERVALOS:
        raise HTTPException(422, f"intervalo deve ser um de {', '.join(grafico.INTERVALOS)}")
    try:
        fonte = None
        if carregar().trading_mode == "testnet":
            fonte = lambda s, i, n: feed.baixar_historico(s, i, n, url=binance.REST_VELAS)
        return painel._texto(grafico.montar("BTCUSDT", intervalo, limite, baixar_fn=fonte))
    except Exception:   # sem internet ou Binance fora: a tela mostra "gráfico indisponível" e o resto continua
        raise HTTPException(503, "velas indisponíveis agora")


class CarteiraPaper(BaseModel):
    BTC: Decimal = Field(ge=0)
    USDT: Decimal = Field(ge=0)


@app.put("/config/carteira-paper")
def gravar_carteira(c: CarteiraPaper, con=Depends(banco)):
    if con.execute("SELECT 1 FROM bot_state WHERE id=1").fetchone():
        raise HTTPException(409, "a carteira simulada só pode mudar antes da primeira operação")
    con.execute("INSERT OR REPLACE INTO settings VALUES ('paper_carteira', ?)", (json.dumps({"BTC": str(c.BTC), "USDT": str(c.USDT)}),))
    con.commit()
    return carteira_paper(con)


class Niveis(BaseModel):
    niveis: list[str]


@app.get("/config/telegram-niveis")
def ler_niveis(con=Depends(banco)):
    return {"niveis": sorted(central.niveis_telegram(con, carregar().telegram_niveis))}


@app.put("/config/telegram-niveis")
def gravar_niveis(n: Niveis, con=Depends(banco)):
    try:
        central.definir_niveis_telegram(con, n.niveis)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"niveis": n.niveis}


@app.get("/cenario")
def ver_cenario(con=Depends(banco)):
    return {"relatorio": cenario.ultimo(con), "provedor": cenario.provedor_escolhido(con),
            "telegram": cenario.ajuste(con, "cenario_telegram", "1") == "1", "tem_chave_gemini": bool(carregar().gemini_key)}


@app.post("/cenario/atualizar")
def pedir_cenario(con=Depends(banco)):
    """Só anota o pedido: quem busca as notícias e chama a IA é o robô."""
    cenario.gravar_ajuste(con, "cenario_pedido", "1")
    con.commit()
    return {"ok": True}


class AjusteCenario(BaseModel):
    provedor: Literal["gemini", "nenhum"] | None = None
    telegram: bool | None = None


@app.put("/config/cenario")
def gravar_cenario(a: AjusteCenario, con=Depends(banco)):
    if a.provedor is not None:
        cenario.gravar_ajuste(con, "ia_provedor", a.provedor)
    if a.telegram is not None:
        cenario.gravar_ajuste(con, "cenario_telegram", "1" if a.telegram else "0")
    con.commit()
    return ver_cenario(con)


# A tela compilada (frontend/dist) sai do mesmo endereço da API: sem CORS, sem outro site falando com o robô.
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="tela")
