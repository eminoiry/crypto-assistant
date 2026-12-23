# Arquitetura

Assistente de grid trading BTC/USDT. Python (FastAPI + SQLite) e React. Modos: simulação (`paper`) e Binance Testnet. Não há modo real.
O objetivo medido é ganho **em moeda (BTC)**, não em USDT. Decisões do usuário: [DECISIONS.md](DECISIONS.md).

## Detalhes

- [Motor](docs/arquitetura/motor.md): robô, grade, estratégias, comandos, atomicidade.
- [Corretoras](docs/arquitetura/corretoras.md): simulação, Testnet, ordens.
- [API e tela](docs/arquitetura/api-e-tela.md): rotas, segurança, telas, avisos, como rodar e testar.

## Processo

`scripts/rodar_robo.py` sobe tudo em um só processo e um só laço asyncio: motor (`backend/engine/servico.py` `servir`) e API + tela (uvicorn em `127.0.0.1:8000`; `--host 0.0.0.0` só com senha).
A API só lê o banco e insere pedidos. Só o motor altera o robô.

## Mapa de módulos

| Caminho | Responsabilidade |
|---|---|
| `backend/config.py` `carregar` | Lê o `.env`; `DB_PATH` relativo vale a partir da raiz do projeto. Modo desconhecido vira `paper`. Testnet usa banco com sufixo `-testnet`. |
| `backend/db/database.py` | Conexão SQLite (WAL) e `MIGRACOES`. |
| `backend/engine/robo.py` `Robo` | Dono do banco, da corretora e da grade. `montar_feed`, `retomar`. |
| `backend/engine/servico.py` `servir` | Tarefas periódicas: feed, comandos, avisos, monitor, corretora, cenário, Telegram. |
| `backend/engine/comandos.py` | Fila `comandos`: `inserir` e `consumir`. |
| `backend/engine/retomar.py` | `repor_perdidas`, `marcar_inicio`. |
| `backend/engine/backtest.py` | Backtest, `caminho` (preços dentro da vela), `REGRAS_BTC`. |
| `backend/strategies/` | `GridBase`, `Conservador`, `Agressivo`, `Spqvj`; fábrica `ESTRATEGIAS`. |
| `backend/exchange/` | Interface `Exchange`, `PaperExchange`, `BinanceExchange`; `carregar`, `modo_do_banco`. |
| `backend/market/` | `candles.py` (`Vela`), `feed.py` (REST, WebSocket, `Feed`), `indicators.py`. |
| `backend/api/` | `main.py` (rotas), `leitura.py` (`/estado`, histórico, curva), `grafico.py` (velas e indicadores). |
| `backend/portfolio/painel.py` | Painel de carteira, curva de ganho, pior queda. |
| `backend/notifications/` | `central.py` (roteia avisos), `telegram.py` (envio e botão Pausar). |
| `backend/analysis/` | `cenario.py` (relatório, proposta de SG), `ia.py` (Gemini), `correlacao.py` (BTC x ETH). |
| `backend/news/` | RSS (`coleta.py`, `sources/`) e calendário (`calendario.py`, `calendario_fixo.json`). |
| `frontend/src/` | Tela React. |
| `tests/` | pytest. `conftest.py` força `paper` e esvazia as chaves da Binance (não as do Telegram). |
| `scripts/` | Ferramentas manuais (tabela abaixo). |

### Scripts (cuidado: alguns agem de verdade)

Só `rodar_robo.py` e `backtest_periodos.py` têm `__main__`. **Os outros rodam por inteiro só de serem importados.**

| Script | Efeito |
|---|---|
| `rodar_robo.py` | Liga o robô. Usa o `.env`: pode operar na Testnet e enviar Telegram. |
| `testar_testnet.py` | **Cria ordens na Testnet**, inclusive a mercado. |
| `testar_telegram.py` | **Envia mensagem real no Telegram.** |
| `telegram_chat_id.py` | Consulta o bot real. |
| `backtest_periodos.py` | Se faltar, baixa e grava `data/btcusdt_1d.json`; reescreve `RESULTADOS_BACKTEST.md`. |
| `backtest_spqvj.py` | Imprime; se faltar `data/btcusdt_1d.json`, baixa e grava. |
| `relatorio_simulacao.py` | Só lê. Usa o banco da configuração (`carregar().db_path`) ou o de `--db`. Só entende banco de **simulação**: com `TRADING_MODE=testnet`, passe `--db data/assistente.db`. |

## Fluxo: vela → grade → ordem → banco → tela

1. `Feed.rodar` recebe velas de 1m pelo WebSocket. Ao (re)conectar, `sincronizar` preenche o histórico pelo REST.
2. `Gravador` grava a vela em `candles`. `Robo.ao_vela` chama `GridBase.tick`.
3. `tick`: `ex.definir_preco` devolve execuções; `processar` fecha degraus e cria as ordens opostas; `ao_preco` confere SL/SG e pendentes.
4. `GridBase.salvar` grava carteira e estado (`bot_state`, `settings`) na mesma transação. Ordens, execuções e avisos entram antes, na mesma conexão.
5. A tela consulta `/estado` a cada 3 s. `leitura.estado` reconstrói o robô a partir do banco, sem rede da corretora.
6. Clique na tela → linha em `comandos` → `comandos.consumir` aplica.

Na Testnet há um segundo caminho, a cada 3 s: `Robo.buscar` → `Robo.aplicar` ([corretoras](docs/arquitetura/corretoras.md)).

## Banco

Quantias, preços e taxas são `Decimal` gravados como TEXT. Datas em ms. Versão em `PRAGMA user_version`.

| Tabela | Conteúdo |
|---|---|
| `settings` | Chave/valor (abaixo). |
| `bot_state` | Uma linha (`id=1`): `estado`, `estrategia`, `simbolo`, `ponto_zero`, `dados_json` (todo o estado da grade). |
| `orders` | Ordens criadas. `id_externo` é o id na corretora; `degrau` é NULL em ordem a mercado. |
| `fills` | Execuções, ligadas a `orders.id`. |
| `candles` | Velas por símbolo, intervalo e abertura. |
| `events` | Avisos: nível, tipo, `lida`, `telegram_estado`, `acao`/`acao_estado`, `operacao`. |
| `comandos` | Pedidos do app/Telegram; `aplicado_ms`, `resultado`. |
| `serie_ganho` | Ganho em moeda, 1 amostra por minuto, 7 dias. |
| `cenarios` | Relatórios JSON, 30 dias. |

Chaves de `settings`:

- Corretora e modo: `modo`, `paper_state`, `binance_state`, `paper_carteira`.
- Robô e painel: `converter_lucro`, `heartbeat`, `queda` (pico e pior queda).
- Telegram: `telegram_niveis`, `telegram_offset`, `tg_nonce`.
- Cenário: `ia_provedor`, `cenario_telegram`, `cenario_pedido`, `cenario_enviado_dia`, `calendario_cache`.

## Invariantes (nunca quebrar)

1. Só o motor altera o robô. API e Telegram inserem em `comandos` (a API também grava ajustes em `settings` e marca avisos como lidos).
2. Velas, comandos e respostas da corretora alteram o robô dentro de `Robo.atomico` ([motor](docs/arquitetura/motor.md#atomicidade-e-recarga)).
3. Comando que pode comprar ou vender a mercado nunca é reaplicado (`NAO_REPETIR`).
4. Pedido sem resposta da corretora nunca é repetido sem conferir antes ([corretoras](docs/arquitetura/corretoras.md#pedido-sem-resposta)).
5. No máximo 1 ordem por degrau. Ordens da grade só nascem em `GridBase._colocar`.
6. Sem dados frescos (`dados_ok`) não nasce ordem da grade nem começa operação.
7. O robô usa só a sua carteira (`base_robo`, `quote_robo`); o resto da conta entra apenas por aporte explícito numa nova operação.
8. O Stop-Loss não vende. A venda depois dele depende do usuário.
9. `Decimal` sempre; nunca float em quantia. A API devolve números como texto (`painel._texto`).
10. Ordens e pedidos assinados só vão à Testnet (`binance.REST` fixo). A Binance de produção só fornece dado público.
11. API só em `127.0.0.1` sem login; na rede de casa só com `APP_SENHA` (D-040); nunca na internet ([segurança](docs/arquitetura/api-e-tela.md#segurança)).
12. Migração antiga não se edita; só se acrescenta em `MIGRACOES`.
13. Um banco é de um modo só (`rodar_robo.py` recusa misturar).
14. Segredos ficam no `.env`; erros e logs não levam chave nem token.
