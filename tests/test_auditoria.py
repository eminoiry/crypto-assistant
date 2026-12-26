"""Fase 11.1: um teste para cada achado da auditoria. A Binance falsa daqui tem saldo de verdade."""
import sqlite3
from decimal import Decimal as D

import pytest

from backend.engine import comandos
from backend.engine.robo import Robo
from backend.exchange import binance
from tests.test_fase11 import Falsa, REGRAS, avisos, cenario, rodar  # noqa: F401 - `cenario` é fixture


class Real(Falsa):
    """Saldos que mudam com as execuções."""

    def __init__(self):
        super().__init__()
        self.saldo = {"BTC": D(1), "USDT": D(100000)}

    def executar(self, cid, qtd=None, preco=None, moeda_taxa=None):
        super().executar(cid, qtd, preco, moeda_taxa)
        o, t = self.ordens[cid], self.trades[-1]
        q, p, taxa = D(t["qty"]), D(t["price"]), D(t["commission"])
        sinal = 1 if o["side"] == "BUY" else -1
        self.saldo["BTC"] += sinal * q - (taxa if t["commissionAsset"] == "BTC" else 0)
        self.saldo["USDT"] -= sinal * q * p + (taxa if t["commissionAsset"] == "USDT" else 0)

    def _responder(self, metodo, caminho, p):
        if caminho == "/api/v3/account":
            return {"balances": [{"asset": k, "free": str(v), "locked": "0"} for k, v in self.saldo.items()]}
        return super()._responder(metodo, caminho, p)


@pytest.fixture
def real(tmp_path, monkeypatch):
    monkeypatch.setattr("tests.test_fase11.Falsa", Real)
    return cenario.__wrapped__(tmp_path)


def confere(api, robo):
    """A invariante de dinheiro: o que mudou na conta é o que mudou no robô, sem execução contada duas vezes."""
    for _ in range(4):
        rodar(robo)
    g = robo.grid
    assert api.saldo["BTC"] - 1 == g.base_robo - g.base_total0
    assert api.saldo["USDT"] - 100000 == g.quote_robo - g.quote_total0
    total = sum(D(l[0]) for l in robo.con.execute("SELECT quantidade FROM fills"))
    assert total == sum(D(t["qty"]) for t in api.trades)
    assert sum(1 for c in api.ordens.values() if c["price"] is None) <= 1      # no máximo uma ordem a mercado


class Queda(BaseException):
    pass


def _quebrar_na(monkeypatch, alvo, nome, n, erro):
    """A n-ésima chamada de `alvo.nome` falha."""
    original, conta = getattr(alvo, nome), [0]

    def f(*a, **k):
        conta[0] += 1
        if conta[0] == n:
            raise erro
        return original(*a, **k)
    monkeypatch.setattr(alvo, nome, f)
    return conta


def _lote(api, robo):
    for c in api.abertas("SELL")[:2] + api.abertas("BUY")[:1]:
        api.executar(c)
    robo.grid.ex.definir_preco("BTCUSDT", D(51100))
    lido = robo.buscar()
    return lambda: robo.aplicar(lido)


def _vender(api, robo):
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    comandos.inserir(robo.con, "decidir", "app", {"opcao": "vender"}, operacao=robo.grid.operacao_id)
    return lambda: comandos.consumir(robo, D(47000))


def _pausar(api, robo):
    comandos.inserir(robo.con, "pausar", "app")
    return lambda: comandos.consumir(robo, D(50000))


def _parar(api, robo):
    comandos.inserir(robo.con, "parar_tudo", "app", operacao=robo.grid.operacao_id)
    return lambda: comandos.consumir(robo, D(50000))


@pytest.mark.parametrize("acao", [_lote, _vender, _pausar, _parar])
@pytest.mark.parametrize("passo", ["_registrar_fill", "_mover", "_evento", "_registrar_ordem", "salvar", "_registrar_mercado", "_abrir_oposta"])
@pytest.mark.parametrize("erro", [sqlite3.OperationalError("database is locked"), Queda()], ids=["erro", "queda"])
def test_interrupcao_em_qualquer_ponto_nao_perde_execucao(real, monkeypatch, acao, passo, erro):
    from backend.strategies.grid_base import GridBase
    con, api, ex, robo = real
    for n in range(1, 9):
        fazer = acao(api, robo)
        conta = _quebrar_na(monkeypatch, GridBase, passo, n, erro)
        try:
            fazer()
        except (Queda, sqlite3.OperationalError):
            pass
        monkeypatch.undo()
        confere(api, robo)
        seguir(api, robo)
        if conta[0] < n:
            break                  # já passou por todos os pontos deste caminho
        con2, api, ex, robo = _novo(con)


def _novo(velho):
    """Cenário limpo no mesmo processo, para a próxima posição da falha."""
    import tempfile
    from pathlib import Path
    mp = pytest.MonkeyPatch()
    mp.setattr("tests.test_fase11.Falsa", Real)
    try:
        return cenario.__wrapped__(Path(tempfile.mkdtemp()))
    finally:
        mp.undo()


def test_vender_interrompido_depois_do_envio_nao_vende_de_novo(real, monkeypatch):
    con, api, ex, robo = real
    fazer = _vender(api, robo)
    _quebrar_na(monkeypatch, type(robo.grid), "_registrar_mercado", 1, Queda())
    with pytest.raises(Queda):
        fazer()
    monkeypatch.undo()
    assert comandos.consumir(robo, D(47000)) == 0                    # o comando não volta para a fila
    assert "interrompido" in con.execute("SELECT resultado FROM comandos ORDER BY id DESC").fetchone()[0]
    confere(api, robo)
    assert len([c for c in api.chamadas if c == ("POST", "/api/v3/order")]) == 7 and robo.grid.base_robo == 0


def test_foto_antiga_da_conta_e_descartada_depois_de_recarregar(real):
    con, api, ex, robo = real
    lido = robo.buscar()
    api.executar(api.abertas("SELL")[0])
    robo.recarregar()
    robo.aplicar(lido)
    confere(api, robo)


@pytest.mark.parametrize("qtd,usdt", [("0.6", "40000"), ("0.03", "2000")])
def test_segunda_operacao_aporta_o_que_falta_e_nao_vende_a_parada(real, qtd, usdt):
    con, api, ex, robo = real
    robo.parar_tudo()
    assert robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": qtd, "usdt_reservado": usdt}) == "ok"
    g = robo.grid
    assert g.base_robo == max(D(qtd), D("0.3")) and g.quote_robo == max(D(usdt), D(20000))
    assert g.lucro_total_em_moeda(D(50000)) == 0 and g.parada == g.base_robo - D(qtd)
    g._stop_loss(D(47000))
    g.decidir("vender", D(47000), confirmado=True)
    assert g.base_robo == g.parada
    confere(api, robo)


# ---------- achados 4 a 17 ----------
def test_api_so_atende_a_propria_maquina(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import config
    from backend.api.main import app
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "a.db"))
    assert TestClient(app, base_url="http://evil.example").get("/health").status_code == 400
    c = TestClient(app)
    for origem in ("http://evil.example", "null"):
        assert c.post("/cenario/atualizar", headers={"origin": origem}).status_code == 403
    assert c.post("/cenario/atualizar", headers={"origin": "http://localhost:5173"}).status_code == 200


@pytest.mark.parametrize("qtd", ["0.0002", "0.00002"])
def test_quantidade_pequena_demais_nao_inicia(real, qtd):
    con, api, ex, robo = real
    robo.parar_tudo()
    r = robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": qtd, "usdt_reservado": "20000"})
    assert r.startswith("falhou") and "pequena" in r


def test_migalha_executada_e_pausa_nao_perdem_o_degrau(real):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0], qtd="0.00002")
    rodar(robo)
    robo.grid.pausar()
    robo.grid.retomar_criacao()
    robo.grid.tick(D(50000))
    vendas = [o for o in ex.ordens_abertas() if o.lado == "SELL"]
    assert sorted(o.quantidade for o in vendas) == [D("0.09998"), D("0.1"), D("0.1")]
    assert len(ex.ordens_abertas()) == 6
    confere(api, robo)


def test_reinicio_da_testnet_sem_ordem_aberta_e_visto_ao_ligar(real):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0])
    rodar(robo)
    api.trades = []                          # a Testnet zerou enquanto o robô estava desligado
    ex.conectar()
    assert ex._ultimo_trade == -1
    rodar(robo)
    assert robo.grid.pausado and "zerada" in avisos(con, "corretora_divergente")[0]


def test_uma_recompra_limite_por_vez_e_nova_operacao_cancela_a_anterior(real):
    con, api, ex, robo = real
    g = robo.grid
    api.executar(api.abertas("SELL")[0])
    rodar(robo)
    g._stop_gain(D(52100))
    g.quote_total0 -= D(3000)                # há USDT de vendas para recomprar
    g.decidir("recomprar_limite", D(50000), confirmado=True)
    with pytest.raises(binance.ErroOrdem):
        g.decidir("recomprar_limite", D(50000), confirmado=True)
    assert robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}) == "ok"
    assert len(api.abertas("BUY")) == 3


def test_sem_internet_a_simulacao_liga(monkeypatch):
    import httpx
    from backend.engine import robo as motor
    from backend.market import feed
    from tests.test_fase8_robo import banco, pedir
    con = banco(); robo = Robo.carregar(con); pedir(con, robo)

    def cai(*a, **k):
        raise httpx.ConnectError("sem rede")
    monkeypatch.setattr(feed, "baixar_periodo", cai)
    motor.retomar(robo, 10**13)
    assert avisos(con, "sem_internet")


def test_paper_nao_repete_numero_de_ordem_a_mercado(real):
    from backend.exchange.paper import PaperExchange
    from backend.db import database
    con = database.conectar(":memory:"); database.iniciar(con)
    ex = PaperExchange({"BTC": D(1), "USDT": D(100000)}, [REGRAS], {"BTCUSDT": D(50000)})
    a = ex.ordem_a_mercado("BTCUSDT", "SELL", D("0.01"))
    ex.salvar(con)
    b = PaperExchange.carregar(con, [REGRAS]).ordem_a_mercado("BTCUSDT", "BUY", D("0.01"))
    assert a.ordem_id != b.ordem_id


def test_spqvj_nao_perde_compra_quando_o_segundo_cancelamento_falha(real):
    con, api, ex, robo = real
    robo.parar_tudo()
    robo.iniciar({"estrategia": "spqvj", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"})
    original, chamadas = ex.cancelar_ordem, []

    def segundo_falha(i):
        chamadas.append(i)
        if len(chamadas) == 2:
            raise binance.Incerto("sem resposta")
        return original(i)
    ex.cancelar_ordem = segundo_falha
    assert robo.grid._cancelar_confirmando() is False
    assert sum(1 for n in robo.grid.niveis.values() if n.ordem or n.pend) == 2


def test_proposta_pendente_nao_some_atras_de_avisos_novos():
    from backend.db import database
    from backend.notifications import central
    con = database.conectar(":memory:"); database.iniciar(con)
    con.execute("INSERT INTO events (tempo_ms,nivel,tipo,mensagem,acao,acao_estado) VALUES (0,'importante','sg','x','aprovar_sg','pendente')")
    for _ in range(60):
        con.execute("INSERT INTO events (tempo_ms,nivel,tipo,mensagem) VALUES (0,'informativo','y','x')")
    assert any(e["acao_estado"] == "pendente" for e in central.listar(con))


def test_telegram_quebrado_e_banco_travado_nao_derrubam_o_robo(monkeypatch):
    import asyncio
    from backend.engine import servico
    from tests.test_fase8_robo import banco
    robo = Robo.carregar(banco())

    class Feed:
        ultimo_erro_callback = None
        def atualizado(self): return True
        async def rodar(self): await asyncio.sleep(3600)

    class Tg:
        tentativas = 0
        async def enviar_pendentes(self, con): pass
        async def polling(self, con):
            Tg.tentativas += 1
            raise sqlite3.OperationalError("database is locked")

    def travado(*a):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(robo, "evento", travado)

    async def t():
        k = asyncio.create_task(servico.servir(robo, Feed(), Tg(), despacho_s=0.01, cmd_s=0.01))
        await asyncio.sleep(0.2)
        assert not k.done() and Tg.tentativas > 1
        k.cancel()
    asyncio.run(t())


def sem_orfas(api, robo):
    g = robo.grid
    usadas = {n.ordem for n in g.niveis.values() if n.ordem} | ({g.ordem_avulsa} if g.ordem_avulsa else set())
    assert {c for c, o in api.ordens.items() if o["status"] in ("NEW", "PARTIALLY_FILLED")} == usadas


@pytest.mark.parametrize("acao", [_lote, _vender, _pausar, _parar])
@pytest.mark.parametrize("quando", ["antes", "depois"])
@pytest.mark.parametrize("erro", [binance.Incerto("sem resposta"), Queda()], ids=["sem_resposta", "queda"])
def test_falha_em_qualquer_chamada_a_binance(real, monkeypatch, acao, quando, erro):
    """A n-ésima chamada falha antes ou depois de a Binance fazer o que foi pedido."""
    con, api, ex, robo = real
    for n in range(1, 30):
        fazer = acao(api, robo)
        original, conta = Real.__call__, [0]

        def f(self, *a, **k):
            conta[0] += 1
            if conta[0] != n:
                return original(self, *a, **k)
            if quando == "depois":
                original(self, *a, **k)
            raise erro
        monkeypatch.setattr(Real, "__call__", f)
        try:
            fazer()
        except (Queda, binance.ErroOrdem):
            pass
        monkeypatch.undo()
        confere(api, robo)
        sem_orfas(api, robo)
        if conta[0] < n:
            break
        con, api, ex, robo = _novo(con)


def test_sugestao_padrao_usa_a_carteira_do_robo(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import config
    from backend.api.main import app
    from backend.db import database
    from backend.market import candles
    from tests.test_fase8_robo import pedir, Vela
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "s.db"))
    con = database.conectar(str(tmp_path / "s.db")); database.iniciar(con)
    candles.salvar(con, [Vela("BTCUSDT", "1m", 1_700_000_000_000, D(50000), D(50000), D(50000), D(50000), D(1), True)])
    robo = Robo.carregar(con); assert pedir(con, robo) == "ok"
    r = TestClient(app).get("/sugestao").json()
    assert D(r["qtd"]) == robo.grid.base_robo and r["aporte"]["btc"] is None


# ---------- achados da documentação: Stop-Gain, início, recompra e proposta ----------
def _sg(api, robo):
    """Um ciclo completo (dá lucro) e o Stop-Gain com a conversão ligada."""
    robo.grid.converter_lucro = True
    api.executar(api.abertas("BUY")[0])
    rodar(robo)
    for c in api.abertas("SELL")[:1]:
        api.executar(c)
    rodar(robo)

    def fazer():
        with robo.atomico():
            robo.grid._stop_gain(D(52100))
            robo.grid.salvar()
    return fazer


def _iniciar(api, robo):
    robo.parar_tudo()
    comandos.inserir(robo.con, "iniciar", "app",
                     {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.6", "usdt_reservado": "40000"})
    return lambda: comandos.consumir(robo, D(50000))


@pytest.mark.parametrize("acao", [_sg, _iniciar])
@pytest.mark.parametrize("onde", ["_evento", "_mercado", "_registrar_mercado", "_montar_grade", "salvar", "api_antes", "api_depois"])
def test_queda_no_stop_gain_e_no_inicio(real, monkeypatch, acao, onde):
    from backend.strategies.grid_base import GridBase
    con, api, ex, robo = real
    for n in range(1, 25):
        fazer = acao(api, robo)
        if onde.startswith("api"):
            original, conta = Real.__call__, [0]

            def f(self, *a, **k):
                conta[0] += 1
                if conta[0] != n:
                    return original(self, *a, **k)
                if onde == "api_depois":
                    original(self, *a, **k)
                raise Queda()
            monkeypatch.setattr(Real, "__call__", f)
        else:
            conta = _quebrar_na(monkeypatch, GridBase, onde, n, Queda())
        try:
            fazer()
        except (Queda, binance.ErroOrdem):
            pass
        monkeypatch.undo()
        if acao is _iniciar:
            comandos.consumir(robo, D(50000))        # o comando que não foi marcado volta para a fila
        confere(api, robo)
        sem_orfas(api, robo)
        if acao is _sg and robo.grid.estado == "ENCERRADO_SG":
            assert robo.grid.resultado_sg
            assert robo.con.execute("SELECT COUNT(*) FROM events WHERE tipo='stop_gain'").fetchone()[0] == 1
        if acao is _iniciar:
            assert robo.grid.estado == "OPERANDO" and robo.grid.base_robo == D("0.6")
        if conta[0] < n:
            break
        con, api, ex, robo = _novo(con)


def test_pausado_o_stop_gain_encerra_sem_vender(real):
    con, api, ex, robo = real
    _sg(api, robo)
    robo.grid.pausar()
    antes = len(api.trades)
    robo.grid._stop_gain(D(52100))
    assert len(api.trades) == antes
    assert robo.grid.resultado_sg["conversao_bloqueada"]["motivo"] == "robô pausado"
    v = robo.grid.opcao_vender_mesmo_assim()
    assert v["viavel"] and v["qtd"] <= min(v["lucro_operacao"], v["lucro_total"])


def test_parar_tudo_nao_diz_que_cancelou_a_recompra_sem_confirmacao(real):
    con, api, ex, robo = real
    g = robo.grid
    api.executar(api.abertas("SELL")[0])
    rodar(robo)
    g._stop_gain(D(52100))
    g.quote_total0 -= D(3000)
    g.decidir("recomprar_limite", D(50000), confirmado=True)
    api.falhar[("DELETE", "/api/v3/order")] = "antes"
    g.parar_tudo()
    assert g.ordem_avulsa and "não confirmou" in avisos(con, "parada_emergencia")[-1]
    g.cancelar_recompra()
    assert con.execute("SELECT status FROM orders ORDER BY id DESC LIMIT 1").fetchone()[0] == "CANCELADA"


def test_proposta_de_stop_gain_expira_quando_a_operacao_para():
    from tests.test_fase8_robo import banco, pedir, PEDIDO
    con = banco(); robo = Robo.carregar(con)
    assert pedir(con, robo, dados={**PEDIDO, "estrategia": "agressivo"}) == "ok"
    assert robo.grid.propor_subida_sg("teste")
    robo.grid.parar_tudo()
    assert con.execute("SELECT acao_estado FROM events WHERE tipo='proposta_sg'").fetchone()[0] == "expirada"


# ---------- reauditoria: depois de cada falha a operação CONTINUA, e nada pode ser vendido em dobro ----------
def cmd(robo, tipo, dados=None, preco=D(50000)):
    comandos.inserir(robo.con, tipo, "app", dados, operacao=robo.grid.operacao_id)
    comandos.consumir(robo, preco)
    return robo.con.execute("SELECT resultado FROM comandos ORDER BY id DESC").fetchone()[0]


def a_mercado(api):
    return [o for o in api.ordens.values() if o["price"] is None]


def seguir(api, robo):
    """Retoma, faz o mercado executar as vendas e depois as compras, e confere que o robô não vendeu o que não tem."""
    for _ in range(3):
        rodar(robo)
    if robo.grid.pausado:
        cmd(robo, "retomar")
    for lado, preco in (("SELL", 51600), ("BUY", 48500)):
        robo.grid.tick(D(50000))
        rodar(robo)
        for c in api.abertas(lado):
            api.executar(c)
        robo.grid.ex.definir_preco("BTCUSDT", D(preco))
        for _ in range(3):
            rodar(robo)
            assert robo.grid.base_robo >= robo.grid.parada
    confere(api, robo)
    # a trava de venda é a última defesa: se ela agiu, algum degrau tentou vender duas vezes
    assert not robo.con.execute("SELECT 1 FROM events WHERE mensagem LIKE '%insuficiente para esta venda%'").fetchone()


@pytest.mark.parametrize("quando", ["antes", "depois", "banco"])
def test_vender_mesmo_assim_nunca_vende_duas_vezes(real, monkeypatch, quando):
    con, api, ex, robo = real
    _sg(api, robo)
    robo.grid.pausar()
    robo.grid._stop_gain(D(52100))
    robo.grid.salvar()
    if quando == "banco":
        _quebrar_na(monkeypatch, type(robo.grid), "_registrar_mercado", 1, sqlite3.OperationalError("locked"))
    else:
        api.falhar[("POST", "/api/v3/order")] = quando
    cmd(robo, "vender_mesmo_assim", preco=D(52100))
    monkeypatch.undo()
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
    for _ in range(4):
        rodar(robo)
    cmd(robo, "vender_mesmo_assim", preco=D(52100))
    assert len(a_mercado(api)) <= 1
    confere(api, robo)


def _sem_resposta_na_venda(monkeypatch, api):
    """A Binance cria a próxima venda, ela executa na hora e a resposta se perde."""
    original, feito = Real.__call__, []

    def f(self, metodo, caminho, *a, **k):
        r = original(self, metodo, caminho, *a, **k)
        if metodo == "POST" and k.get("side") == "SELL" and not feito:
            feito.append(1)
            self.executar(k["newClientOrderId"])
            raise binance.Incerto("x")
        return r
    monkeypatch.setattr(Real, "__call__", f)


def test_venda_sem_resposta_que_executou_nao_e_recriada(real, monkeypatch):
    con, api, ex, robo = real
    cmd(robo, "pausar")
    cmd(robo, "retomar")
    _sem_resposta_na_venda(monkeypatch, api)
    with robo.atomico():
        robo.grid.tick(D(50000))
    monkeypatch.undo()
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
    seguir(api, robo)
    assert "insuficiente" not in " ".join(avisos(con, "ordem_adiada"))      # a trava de venda não precisou agir


def test_oposta_criada_e_executada_antes_da_queda_nao_e_recriada(real, monkeypatch):
    con, api, ex, robo = real
    api.executar(api.abertas("BUY")[0])
    robo.grid.ex.definir_preco("BTCUSDT", D(49400))
    lido = robo.buscar()
    _sem_resposta_na_venda(monkeypatch, api)      # a oposta (venda) executa, e o processo cai antes de salvar
    _quebrar_na(monkeypatch, type(robo.grid), "salvar", 1, Queda())
    with pytest.raises(Queda):
        robo.aplicar(lido)
    monkeypatch.undo()
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
    for _ in range(4):
        rodar(robo)
    assert len([o for o in api.ordens.values() if o["side"] == "SELL" and o["price"] == "50000"]) == 1   # a oposta, uma só
    seguir(api, robo)
    assert "insuficiente" not in " ".join(avisos(con, "ordem_adiada"))


@pytest.mark.parametrize("acao", ["pausar", "parar_tudo"])
def test_cancelamento_com_negocio_atrasado_nao_vende_demais(real, acao):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0], qtd="0.09")
    escondido = api.trades.pop()                 # a Binance já cancelou, mas o negócio ainda não aparece
    cmd(robo, acao)
    if acao == "parar_tudo":                     # não começa outra grade sem saber o que aconteceu
        r = robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"})
        assert r.startswith("falhou")
    api.trades.append(escondido)
    for _ in range(3):
        rodar(robo)
    if acao == "pausar":
        seguir(api, robo)
    else:
        confere(api, robo)


@pytest.mark.parametrize("via", ["spqvj", "reiniciar"])
def test_reinicio_nao_usa_a_moeda_parada(real, via):
    con, api, ex, robo = real
    robo.parar_tudo()
    assert robo.iniciar({"estrategia": "spqvj" if via == "spqvj" else "conservador", "espaco": "0.01",
                         "qtd": "0.03", "usdt_reservado": "2000"}) == "ok"
    parada = robo.grid.parada
    if via == "spqvj":
        for c in api.abertas("BUY"):
            api.executar(c)
        rodar(robo)
        for _ in range(2):
            robo.grid.tick(D(48900))
            rodar(robo)
    else:
        robo.grid._stop_loss(D(47000))
        robo.grid.salvar()
        cmd(robo, "decidir", {"opcao": "reiniciar"}, D(47000))
    assert robo.grid.estado == "OPERANDO" and robo.grid.operacao_id > 1
    assert robo.grid.parada == parada and robo.grid._a_vender() < D("0.06")


def test_ordem_a_mercado_que_chega_atrasada_nao_e_repetida(real, monkeypatch):
    con, api, ex, robo = real
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 60_000)
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    original, guardado = Real.__call__, []

    def f(self, metodo, caminho, *a, **k):
        if metodo == "POST" and not guardado:
            guardado.append(k)
            raise binance.Incerto("x")
        return original(self, metodo, caminho, *a, **k)
    monkeypatch.setattr(Real, "__call__", f)
    cmd(robo, "decidir", {"opcao": "vender"}, D(47000))
    rodar(robo)
    cmd(robo, "decidir", {"opcao": "vender"}, D(47000))
    original(api, "POST", "/api/v3/order", **guardado[0])      # a primeira só agora chega à Binance
    for _ in range(3):
        rodar(robo)
    assert len(a_mercado(api)) == 1
    confere(api, robo)


def test_recompra_limite_e_a_mercado_nao_somam(real):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0])
    rodar(robo)
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    assert cmd(robo, "decidir", {"opcao": "recomprar_limite"}, D(47000)) == "ok"
    assert cmd(robo, "decidir", {"opcao": "recomprar_mercado"}, D(47000)).startswith("falhou")
    assert not a_mercado(api)


def test_execucao_recuperada_no_stop_loss_entra_no_historico(real):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0])
    ex.definir_preco("BTCUSDT", D(50600))
    api.falhar[("POST", "/api/v3/order")] = "depois"
    rodar(robo)                                    # recompra enviada, resposta perdida
    orfa = next(c for c, o in api.ordens.items() if o["status"] == "NEW" and c not in robo.grid.ex._ordens)
    api.executar(orfa)
    api.executar(api.abertas("BUY")[0])            # o cancelamento é recusado: o robô lê os negócios ali mesmo
    with robo.atomico():
        robo.grid.tick(D(47900))                   # stop-loss antes da conferência
    confere(api, robo)


def test_stop_gain_sem_resposta_nao_diz_que_a_venda_falhou(real):
    con, api, ex, robo = real
    fazer = _sg(api, robo)
    api.falhar[("POST", "/api/v3/order")] = "depois"
    fazer()
    assert "sem confirmação" in avisos(con, "conversao_falhou")[0]


@pytest.mark.parametrize("erro", [binance.Incerto("x"), Queda()], ids=["sem_resposta", "queda"])
@pytest.mark.parametrize("acao", [_lote, _vender, _pausar, _parar, _sg, _iniciar])
def test_ordem_que_executa_e_some_em_qualquer_pedido(real, monkeypatch, acao, erro):
    """A Binance faz o pedido (a ordem criada já executa), o robô não fica sabendo, e a operação continua."""
    con, api, ex, robo = real
    for n in range(1, 25):
        fazer = acao(api, robo)
        original, conta = Real.__call__, [0]

        def f(self, metodo, caminho, *a, **k):
            conta[0] += 1
            r = original(self, metodo, caminho, *a, **k)
            if conta[0] == n:
                if metodo == "POST" and k.get("type") != "MARKET":
                    self.executar(k["newClientOrderId"])
                raise erro
            return r
        monkeypatch.setattr(Real, "__call__", f)
        try:
            fazer()
        except (Queda, binance.ErroOrdem):
            pass
        monkeypatch.undo()
        monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
        if acao is _iniciar:
            comandos.consumir(robo, D(50000))
        seguir(api, robo)
        assert robo.grid.base_robo >= robo.grid.parada >= 0
        if conta[0] < n:
            break
        con, api, ex, robo = _novo(con)


@pytest.mark.parametrize("conhecida", [True, False], ids=["conhecida", "desconhecida"])
def test_limpeza_de_orfa_parcial_espera_o_negocio(real, monkeypatch, conhecida):
    con, api, ex, robo = real
    venda = api.abertas("SELL")[0]
    original = Real.__call__

    def f(self, metodo, caminho, *a, **k):
        if metodo == "DELETE" and k.get("origClientOrderId") == venda:
            raise binance.Incerto("x")
        return original(self, metodo, caminho, *a, **k)
    monkeypatch.setattr(Real, "__call__", f)
    cmd(robo, "parar_tudo")                       # esta venda continua viva na Binance
    monkeypatch.undo()
    monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
    api.executar(venda, qtd="0.09")
    escondido = api.trades.pop()
    if not conhecida:                             # como depois de uma queda: o robô não a tem registrada
        del robo.corretora._ordens[venda]
        robo.corretora._numero = {n: c for n, c in robo.corretora._numero.items() if c != venda}
    rodar(robo)
    assert api.ordens[venda]["status"] == "CANCELED"
    pedido = {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}
    assert robo.iniciar(pedido).startswith("falhou")
    api.trades.append(escondido)
    confere(api, robo)
    assert robo.iniciar(pedido) == "ok"
    confere(api, robo)


def test_recompra_que_sumiu_da_binance_deixa_de_ser_mostrada(real):
    con, api, ex, robo = real
    api.executar(api.abertas("SELL")[0])
    rodar(robo)
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    assert cmd(robo, "decidir", {"opcao": "recomprar_limite"}, D(47000)) == "ok"
    api.ordens[robo.grid.ordem_avulsa]["status"] = "CANCELED"
    rodar(robo)
    assert robo.grid.ordem_avulsa is None


def test_stop_gain_automatico_nao_vende_a_moeda_parada(real):
    con, api, ex, robo = real
    robo.parar_tudo()
    assert robo.iniciar({"estrategia": "conservador", "espaco": "0.01", "qtd": "0.03", "usdt_reservado": "2000"}) == "ok"
    g = robo.grid
    g.converter_lucro = True
    for c in api.abertas("SELL"):
        api.executar(c)
    rodar(robo)
    g = robo.grid
    g.quote_total0 -= D(5000)                     # força um lucro maior que a moeda desta operação
    g.quote0 -= D(5000)
    g._stop_gain(D(52100))
    assert g.base_robo >= g.parada


@pytest.mark.parametrize("primeira", [True, False], ids=["primeira", "segunda"])
@pytest.mark.parametrize("executa", [True, False], ids=["executou", "so_criou"])
def test_queda_no_meio_do_inicio_continua_o_inicio(real, monkeypatch, primeira, executa):
    con, api, ex, robo = real
    pedido = {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}
    for n in range(1, 7):                          # cai depois da n-ésima ordem criada
        robo.parar_tudo()
        if primeira:
            robo.grid = None
            con.execute("DELETE FROM bot_state")
            con.commit()
        original, conta = Real.__call__, [0]

        def f(self, metodo, caminho, *a, **k):
            r = original(self, metodo, caminho, *a, **k)
            if metodo == "POST":
                conta[0] += 1
                if conta[0] == n:
                    if executa:
                        self.executar(k["newClientOrderId"])
                    raise Queda()
            return r
        monkeypatch.setattr(Real, "__call__", f)
        with pytest.raises(Queda), robo.atomico():      # o mesmo invólucro dos comandos
            robo.iniciar(pedido)
        monkeypatch.undo()
        monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
        assert robo.grid.estado == "OPERANDO"
        for _ in range(3):
            rodar(robo)
        if robo.grid.pausado:
            cmd(robo, "retomar")
        for _ in range(3):
            robo.grid.tick(D(50000))
            rodar(robo)
        g = robo.grid
        assert g.base_robo >= g.parada >= 0 and g.quote_robo >= 0
        assert g.invariante_ok(), {k: (v.lado, v.pend) for k, v in g.niveis.items()}
        confere(api, robo)
        con, api, ex, robo = _novo(con)


def test_ordem_antiga_de_outro_banco_avisa_e_libera(real):
    con, api, ex, robo = real
    robo.parar_tudo()
    api("POST", "/api/v3/order", newClientOrderId="ca-1-9", side="SELL", type="LIMIT_MAKER", quantity="0.1", price="50500")
    api.executar("ca-1-9", qtd="0.04")
    robo.corretora._ultimo_trade = api.trades[-1]["id"]        # o banco atual começou a ler depois desse negócio
    for _ in range(3):
        rodar(robo)
    assert api.ordens["ca-1-9"]["status"] == "CANCELED" and not robo.corretora.sem_desfecho("BTCUSDT")
    assert "antiga" in avisos(con, "corretora_divergente")[-1]


def test_ordem_a_mercado_com_negocio_muito_atrasado_continua_bloqueada(real):
    con, api, ex, robo = real
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    api.falhar[("POST", "/api/v3/order")] = "depois"
    cmd(robo, "decidir", {"opcao": "vender"}, D(47000))
    escondido = api.trades.pop()
    for _ in range(8):
        rodar(robo)
    cmd(robo, "decidir", {"opcao": "vender"}, D(47000))
    assert len(a_mercado(api)) == 1 and robo.corretora.sem_desfecho("BTCUSDT")
    api.trades.append(escondido)
    confere(api, robo)
    assert robo.grid.base_robo == 0


def test_reiniciar_nao_transforma_moeda_da_operacao_em_parada(real):
    """Depois do SL o robô está cheio de moeda que ELE comprou: ela continua sendo da operação."""
    con, api, ex, robo = real
    for c in api.abertas("BUY"):
        api.executar(c)
    rodar(robo)
    robo.grid._stop_loss(D(47000))
    robo.grid.salvar()
    assert robo.grid.parada == 0
    assert cmd(robo, "decidir", {"opcao": "reiniciar"}, D(47000)) == "ok" or robo.grid.estado == "OPERANDO"
    assert robo.grid.parada == 0
    robo.grid._stop_loss(D(40000))
    robo.grid.salvar()
    cmd(robo, "decidir", {"opcao": "vender"}, D(40000))
    for _ in range(3):
        rodar(robo)
    assert robo.grid.base_robo < D("0.00002")


@pytest.mark.parametrize("executa", [True, False], ids=["executou", "so_criou"])
@pytest.mark.parametrize("via", ["inicio", "troca"])
def test_queda_no_meio_do_inicio_do_spqvj(real, monkeypatch, via, executa):
    """O SPQVJ monta a própria grade (e a troca para Conservador monta outra): as duas salvam antes de enviar."""
    con, api, ex, robo = real
    pedido = {"estrategia": "spqvj", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}
    for n in range(1, 3 if via == "inicio" else 7):
        robo.parar_tudo()
        preco = D(50000)
        if via == "troca":
            assert robo.iniciar(pedido) == "ok"
            preco = D(48900)
        original, conta = Real.__call__, [0]

        def f(self, metodo, caminho, *a, **k):
            r = original(self, metodo, caminho, *a, **k)
            if metodo == "POST":
                conta[0] += 1
                if conta[0] == n:
                    if executa:
                        self.executar(k["newClientOrderId"])
                    raise Queda()
            return r
        monkeypatch.setattr(Real, "__call__", f)
        with pytest.raises(Queda), robo.atomico():
            robo.iniciar(pedido) if via == "inicio" else robo.grid.tick(preco)
        monkeypatch.undo()
        monkeypatch.setattr(binance, "PRAZO_INCERTO_MS", 0)
        for _ in range(4):
            rodar(robo)
        if robo.grid.pausado:
            cmd(robo, "retomar", preco=preco)
        for _ in range(3):
            robo.grid.tick(preco)
            rodar(robo)
        g = robo.grid
        confere(api, robo)
        assert g.estado == "OPERANDO" and g.base_robo >= g.parada >= 0 and g.quote_robo >= 0 and g.invariante_ok()
        con, api, ex, robo = _novo(con)


def test_primeira_operacao_espera_pedido_sem_resposta(real):
    con, api, ex, robo = real
    robo.parar_tudo()
    robo.grid = None
    robo.corretora._incertas["ca-1-0"] = "limite"
    pedido = {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"}
    assert "sem confirmação" in robo.iniciar(pedido)


def test_vender_mesmo_assim_nao_toca_na_moeda_parada(real):
    """D-037: mesmo que o lucro seja maior, vende no máximo a moeda desta operação."""
    con, api, ex, robo = real
    g = robo.grid
    from backend.strategies.grid_base import ENCERRADO_SG
    g.estado, g.base_robo, g.parada = ENCERRADO_SG, D("0.5"), D("0.499")
    g.resultado_sg = {"conversao_bloqueada": {"lucro_operacao": D("0.01"), "lucro_total": D("0.01")}}
    assert g.opcao_vender_mesmo_assim()["qtd"] == D("0.001")
    g.parada = D("0.5")
    assert not g.opcao_vender_mesmo_assim()["viavel"]


def test_escolha_antiga_do_haiku_vira_sem_ia(tmp_path):
    from backend.analysis import cenario as cen
    from backend.db import database
    con = database.conectar(str(tmp_path / "a.db"))
    database.iniciar(con)
    cen.gravar_ajuste(con, "ia_provedor", "anthropic")
    assert cen.provedor_escolhido(con) == "nenhum"


def test_erro_no_meio_do_inicio_nao_responde_falhou(real, monkeypatch):      # CRYP-23
    from backend.strategies import grid_base
    con, api, ex, robo = real
    robo.parar_tudo()
    monkeypatch.setattr(grid_base.GridBase, "_enviar_iniciais", lambda s: 1 / 0)
    r = cmd(robo, "iniciar", {"estrategia": "conservador", "espaco": "0.01", "qtd": "0.3", "usdt_reservado": "20000"})
    assert (r, robo.grid.estado) == ("ok", "OPERANDO")
    assert "está salva" in avisos(con, "erro_interno")[-1]


def test_orfa_cancelada_na_limpeza_nao_fica_aberta_no_historico(real, monkeypatch):      # CRYP-25
    con, api, ex, robo = real
    venda = api.abertas("SELL")[0]
    original = Real.__call__

    def sem_resposta(self, metodo, caminho, *a, **k):
        if metodo == "DELETE" and k.get("origClientOrderId") == venda:
            raise binance.Incerto("x")
        return original(self, metodo, caminho, *a, **k)

    monkeypatch.setattr(Real, "__call__", sem_resposta)
    cmd(robo, "parar_tudo")
    monkeypatch.setattr(Real, "__call__", original)
    api.executar(venda, qtd="0.09")
    for _ in range(3):
        rodar(robo)
    assert con.execute("SELECT status FROM orders WHERE id_externo=?", (venda,)).fetchone()[0] == "CANCELADA"


def test_ordem_recuperada_tem_o_rotulo_certo_no_historico(real):      # CRYP-25
    from backend.exchange.base import Ordem
    con, api, ex, robo = real
    robo.parar_tudo()
    robo.corretora.recuperadas += [Ordem("r-mercado", "BTCUSDT", "SELL", D(50000), D("0.1"), degrau=0),
                                   Ordem("r-limite", "BTCUSDT", "SELL", D(51000), D("0.1"))]
    robo.grid.processar([])
    degraus = dict(con.execute("SELECT id_externo, degrau FROM orders WHERE id_externo LIKE 'r-%'").fetchall())
    assert degraus == {"r-mercado": None, "r-limite": 0}      # sem degrau = "mercado" na tela


def test_ordem_com_negocios_antes_e_depois_do_banco_nao_bloqueia_para_sempre(real, monkeypatch):      # CRYP-24
    con, api, ex, robo = real
    robo.parar_tudo()
    api("POST", "/api/v3/order", newClientOrderId="ca-1-9", side="SELL", type="LIMIT_MAKER", quantity="0.1", price="50500")
    api.executar("ca-1-9", qtd="0.04")                              # antes deste banco
    robo.corretora._ultimo_trade = api.trades[-1]["id"]
    original, feito = Real.__call__, []

    def executa_ao_cancelar(self, metodo, caminho, *a, **k):
        if metodo == "DELETE" and k.get("origClientOrderId") == "ca-1-9" and not feito:
            feito.append(1)
            self.executar("ca-1-9", qtd="0.03")                     # depois: esta parte é deste banco
        return original(self, metodo, caminho, *a, **k)

    monkeypatch.setattr(Real, "__call__", executa_ao_cancelar)
    for _ in range(9):
        rodar(robo)
    assert not robo.corretora.sem_desfecho("BTCUSDT")
    assert robo.corretora.ordem("ca-1-9").executada == D("0.03")    # só o que é deste banco, sem contar em dobro
    assert sum("de antes deste banco" in m for m in avisos(con, "corretora_divergente")) == 1
