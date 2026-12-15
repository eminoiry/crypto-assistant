"""API interna (FastAPI), fina de propósito: LÊ avisos e INSERE comandos. Quem altera o robô é só o motor.
Escuta só em 127.0.0.1 (uvicorn --host 127.0.0.1). Autenticação entra na Fase 12."""
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from backend.config import carregar
from backend.db import database
from backend.engine import comandos
from backend.notifications import central
from backend.portfolio import painel

app = FastAPI(title="Assistente de Trading")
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
    try:
        return {"id": comandos.inserir(con, c.tipo, "app", c.dados, c.evento_id, c.operacao)}
    except ValueError as e:
        raise HTTPException(422, str(e))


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
