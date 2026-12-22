# Assistente de Investimentos e Grid Trading (Binance)

Objetivo: crescer o capital **na própria moeda** (mais BTC, não mais dólar). Começa **sempre simulado**.
Plano completo: `PLANO_PILOTO_ASSISTENTE_TRADING.md`. Status: **Fases 1 a 10 de 12 aprovadas**. Taxa: descontada da moeda recebida (gatilho A, decidido).

## Instalar
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Rodar e testar
```bash
cd frontend && npm install && npx vite build && cd ..   # monta a interface (uma vez, e a cada mudança nela)
python scripts/rodar_robo.py                            # robô + API + interface em http://127.0.0.1:8000
pytest
```
Só a API, sem o robô: `uvicorn backend.api.main:app --reload`. Desenvolvendo a interface: `cd frontend && npm run dev`.

## Design
Regras da interface em `DESIGN.md`.

## Segurança
- Modo real fica desligado (`TRADING_MODE=paper`). Nunca habilite saque na chave da Binance.
- O `.env` nunca vai para o Git.
- Os gatilhos A, B e D estão decididos (ver `.env.example`); o C (fonte de notícias de reserva): Cointelegraph Brasil.

## Decisões de arquitetura
- Exchange é **síncrona** (simples); o motor assíncrono a chama via `asyncio.to_thread`.
- Quantias e preços usam `Decimal` (nunca float).
- A carteira do `PaperExchange` é salva no banco (`salvar` / `carregar`); o motor (Fase 4) deve chamar `salvar` a cada execução.
- Velas: histórico por REST pública (`baixar_historico`) e tempo real por WebSocket (`Feed`, reconecta sozinho). `Feed.atualizado()` fica falso se os dados envelhecerem; o motor deve parar de criar ordens nesse caso.
- Indicadores em `backend/market/indicators.py`: média móvel, RSI, ATR, volatilidade, suporte/resistência.
- `sincronizar()` grava o histórico no banco; o `Feed` o chama a cada (re)conexão para não deixar buracos. Use `Feed(..., Gravador(caminho_db), ao_conectar=lambda: sincronizar(caminho_db, ...))` para gravar cada vela ao vivo. Erros do nosso callback ficam em `ultimo_erro_callback` e não derrubam a conexão.

## Motor de grid (Fase 4)
- `backend/strategies/grid_base.py` (+ `conservador.py`): grade 3+3 geométrica (5% padrão), sempre 1 ordem por degrau.
  Venda executada → recompra com todo o USDT recebido; compra executada → revende só o necessário para recuperar o USDT (a moeda extra é o lucro).
- **Decisões do usuário (gatilho B):** lucro = patrimônio final − inicial **em moeda** (pode ser negativo); o botão "Converter lucro" só vende se for positivo;
  ao tocar o SG com o botão desligado nada é vendido nem comprado. O robô usa só o **USDT reservado** (campo informado pelo usuário; sugestão = moeda × P0) e nunca vende moeda para completar.
- Stop-Loss: cancela ordens e pausa (`PAUSADO_SL`). Pós-SG/SL há o cartão de decisão (`opcoes_decisao` / `decidir(..., confirmado=True)`): manter, vender (só SL), recomprar a mercado ou limite (só com USDT gerado pelas vendas) ou reiniciar a grade.
- Backtest (`backend/engine/backtest.py`): velas → caminho O-L-H-C (alta) ou O-H-L-C (baixa); relata em moeda e compara com "só segurar".
- Executor de simulação (`backend/engine/runner.py`): `montar_paper(caminho_db, grid)` liga Feed → grava velas → grid simulado → salva, e o grid só cria ordens com o feed atualizado (testado com WebSocket falso; a execução ao vivo de ponta a ponta ainda não foi feita). Um grid em alta forte termina com MENOS moeda que só segurar (o app avisará e sugerirá SPQVJ).

### Fica para depois (de propósito)
- Fase 5: entregar os eventos (`events`) como avisos no app e no Telegram; aprovação do SG (Agressiva).
- Fase 6: SPQVJ (o aviso de alta forte já o cita).
- Fase 11: conciliar ordens com a Binance real ao reiniciar; taxa lida da conta.

### Limites conhecidos
- O backtest real de 1h (1000 velas, 41 dias) foi substituído pelo [RESULTADOS_BACKTEST.md](RESULTADOS_BACKTEST.md); não tire conclusões dele.

## Condições da aprovação da Fase 4
1. **Operação atual × total acumulado** (feito): `grid.resumo(preco)` devolve os dois. `reiniciar` (e, na Fase 6, a troca SPQVJ → Conservador) só zera a operação atual; ciclos, taxas e a comparação com "só segurar" continuam acumulando desde a primeira operação.
2. **Backtest em vários períodos** (feito): `python scripts/backtest_periodos.py` → [RESULTADOS_BACKTEST.md](RESULTADOS_BACKTEST.md) (velas diárias, 1 ano cada: alta, queda, lateral; com e sem taxa; parar × reiniciar após SL/SG). Velas diárias escondem as oscilações do dia, então os ciclos reais seriam mais.
3. **Simulação de ponta a ponta com dados reais** (script pronto, **rodada de dias PENDENTE, é com você**). Só testei alguns minutos, com uma parada e retomada. **A Fase 11 só começa depois do relatório dessa rodada.** Na Fase 11, a Testnet será testada com WebSocket real.
   Protocolo:
   1. Rode a partir de uma **cópia** da pasta do projeto (novo `.venv` + `pip install -r requirements.txt`), para as mudanças das próximas fases não alterarem o código durante a medição.
   2. Inicie com `caffeinate -i python scripts/simular_ao_vivo.py` (o Mac não dorme sozinho).
   3. Durante a rodada: uma vez, desligue o Wi-Fi por ~5 min; outra vez, pare com Ctrl+C, espere pelo menos 30 min e inicie de novo.
   4. Ao fim, `python scripts/relatorio_simulacao.py`. **Passa se:** pelo menos 1 `robo_retomado`, 0 buracos nas velas, grade íntegra, `erro_cb None` nas linhas do console **e** a linha "Última vela de 1m gravada vs último sinal de vida" do relatório mostrando **OK** (menos de 2 min). Atenção: nesta cópia mais antiga o aviso `feed_reconectou` conta também tentativas de reconexão que falharam; ele não prova que a conexão voltou. O que prova é a última vela gravada estar fresca e sem buracos depois de religar o Wi-Fi.
4. **Aviso de alta forte** (evento feito; **entrega no app e no Telegram é da Fase 5**): durante a operação, uma vez por operação, quando todas as vendas executaram e o grid está atrás de só segurar, grava o evento `alta_forte` (nível importante). A Fase 5 precisa entregá-lo no app **e** no Telegram.

### Regra do "Converter lucro"
Com o botão ligado, ao tocar o SG só vende se o lucro da **operação** e o **total acumulado** estiverem positivos, e no máximo o menor dos dois. Os dois números aparecem no evento do SG. **DECIDIDO.** Quando a venda é bloqueada, o app explica o motivo e oferece "Vender mesmo assim" (com confirmação, só o número positivo, limitado à moeda que o robô tem); o robô nunca vende sozinho contra a regra.

## Fase 5: estratégia Agressiva e notificações

**Agressiva** (`backend/strategies/agressivo.py`): o Stop-Loss sobe um degrau a cada marco (+1, +2, +3) e nunca desce; novo ciclo de operação zera os marcos (os totais não). O Stop-Gain só sobe com **aprovação**: `propor_subida_sg(motivo)` cria um pedido (uma proposta por vez, o SG atual vale até aprovar); ao aprovar, o motor confere que ainda é a mesma operação e que o novo SG está acima do preço e do SG atual. Quem propõe é o relatório de cenários (`propor_sg`): a IA vê alta, o Ethereum confirma (andam juntos em 30 dias ≥ 0,6, ETH subiu em 7 dias e o Bitcoin não está caro), o preço está acima do início e não houve proposta em 24 h.

**Pausa** (decidida no gatilho D e ajustada pelo usuário): cancela as ordens abertas, que viram pendentes e são recriadas quando você retoma no app; nada é comprado nem vendido enquanto pausado. SL, SG e contabilidade continuam valendo. Numa ordem parcial, a parte já executada gera a ordem oposta (pendente) e o resto é cancelado. Enquanto pausado o mercado pode passar pelos degraus sem executar nada; ao retomar, degraus que o preço já cruzou ficam pendentes até o preço voltar. A recompra limite pedida por você (fora da grade) não é cancelada. Retomar só no app.

**Portão único de ordens** (`GridBase._colocar`): pausa ou dados de mercado velhos viram ordem "pendente". Antes, uma execução podia criar a ordem oposta mesmo com dados velhos.

**Arquitetura dos avisos**
- O motor é o único que altera o robô. App e Telegram só **inserem comandos** (`comandos`); o motor os aplica a cada ~1,5 s (não depende de haver preços), na mesma transação que salva o estado, e rejeita comandos de operação antiga.
- Avisos = tabela `events` (com estado por canal). O app lê a tabela; o Telegram tem fila própria com tentativas, e falha dele nunca afeta o robô nem o app.
- API (`backend/api/main.py`, só `127.0.0.1`; autenticação na Fase 12): `GET /notificacoes`, `POST /notificacoes/{id}/lida`, `POST /comandos`, `GET/PUT /config/telegram-niveis`.

**Telegram** (HTTP direto com `httpx`, sem biblioteca nova, para manter o projeto simples)
1. Crie o bot com @BotFather e ponha o token em `.env` (`TELEGRAM_BOT_TOKEN`). Nunca cole o token em conversa.
2. Mande `/start` ao bot e rode `python scripts/telegram_chat_id.py`; copie o número para `TELEGRAM_CHAT_ID`.
3. Níveis enviados: padrão crítico + importante (mude no app). O aviso `alta_forte` vai **sempre**.
4. Só o seu chat é atendido (os outros são ignorados sem resposta). O único botão é **Pausar robô**, com confirmação de uso único que vence em 5 min. O token nunca é registrado (erros guardam só o tipo da exceção).
5. **Teste real no Telegram é seu**: aqui só testei com um Telegram de mentira.

**Mapa dos avisos do plano (seção 7)**
| Aviso | Evento | Estado |
|---|---|---|
| Operação iniciada / ordem executada | `operacao_iniciada`, `ordem_executada` | feito (informativo) |
| Stop-gain / stop-loss | `stop_gain`, `stop_loss` | feito |
| Pedido de aprovação do SG | `proposta_sg` | feito (no app; sem botão no Telegram) |
| Robô offline / voltou | `robo_retomado` | só ao voltar; indicador "ativo/inativo" na Fase 8 |
| Falha de conexão/API | `feed_sem_dados` (caiu), `feed_reconectou` (só quando volta de verdade, com o tempo fora), `erro_interno` | feito |
| Alta forte | `alta_forte` | feito, sempre no Telegram |
| Saldo de BNB baixo | | N/A (taxa descontada da moeda) |
| Reposicionamento SPQVJ / troca de modo | | Fase 6 |
| Resumo diário do cenário | `resumo_cenario` | pronto (Fase 9) |
| Cartão de decisão, "Vender mesmo assim" na tela | `decidir`, `vender_mesmo_assim` (comandos) | pronto (tela na Fase 8) |

**Telegram fora do ar não perde avisos:** queda de rede não gasta tentativa (espera com backoff até 5 min e reenvia); respeita o limite 429; só desiste de um aviso após 24 h ou 5 erros HTTP; avisos que saem atrasados mostram a hora em que aconteceram.

**Comandos que usam o preço** (`decidir`, `vender_mesmo_assim`, `aprovar_sg`) exigem informar a operação e são recusados (com aviso) se os dados de mercado estiverem velhos.

**Interface (Fase 8):** aprovações, cartão de decisão e "Vender mesmo assim" funcionam na tela.

## Fase 6: estratégia SPQVJ ("Só Paro Quando Ver Jesus")
Para alta constante. `backend/strategies/spqvj.py`:
- Só **2 compras reais** (-1 e -2); **nenhuma venda**. A moeda do robô fica parada e sobe com o mercado.
- **Ordem-fantasma** em +1 (só no sistema). Quando o preço a toca, o robô **cancela as compras, confirma o cancelamento e só então cria as novas** mais acima (P0 sobe; em salto grande sobe vários degraus de uma vez). Se o cancelamento falhar (a ordem executou), nada novo é criado e tenta de novo no próximo preço.
- Se o **-1 executar**, a compra fica (queda pequena). Se o preço tocar o **-2**, o SPQVJ acaba e o robô vira **Conservador no preço atual** (novo P0), com a grade 3+3 dimensionada ao que a moeda e o USDT do robô permitem. **O acumulado não zera** (totais, ciclos, taxas e a comparação com "só segurar" continuam).
- Sem moeda/USDT para montar a grade: fica parado e pede decisão (aviso crítico `spqvj_sem_saldo`).
- Se a troca for pedida com dados de mercado velhos, ela espera (`troca_pendente`) e acontece no primeiro preço atualizado.
- **DECIDIDO pelo usuário:** (1) o SPQVJ usa o **mesmo espaçamento da grade** (1% por padrão); (2) SL/SG do Conservador continuam **em degraus** (4 degraus; a 1% ficam a ~4% de P0); (3) **sem Stop-Loss nem Stop-Gain no modo SPQVJ**: quem protege é o gatilho do -2, e depois da troca vale o SL/SG normal do Conservador.
- **Riscos conhecidos dessas escolhas** (medidos nos últimos 14 dias, com queda de 21%): a 1%, o SPQVJ ficou ativo ~1 dia antes de desarmar (a 5%, ~2,5 dias), e o SL de 4 degraus a 1% fica perto do ruído do mercado. Revisar na Fase 11, com dados reais.
- Avisos: cada reposicionamento é `informativo` (aparece no app; para receber no Telegram, inclua o nível informativo); a troca para Conservador é `importante`.
- Gravação: depois da troca, o robô é salvo como `conservador`. `backend/strategies/ESTRATEGIAS` mapeia nome → classe.
- Espaço entre degraus: **1% por padrão** (decidido), configurável por `GRID_ESPACO` no `.env` ou `--espaco` nos scripts. O plano original dizia 5%.
- `python scripts/simular_ao_vivo.py --estrategia spqvj` simula com dados reais. `python scripts/backtest_spqvj.py` compara SPQVJ x Conservador nos 5 períodos (velas diárias: não captam as oscilações do dia).

## Fase 7: painel de carteira (backend)
`backend/portfolio/painel.py` + rota `GET /carteira` (só leitura; a tela é da Fase 8). Todo número sai em **texto** (Decimal), nunca float.
- **Número principal na tela (DECIDIDO): o ganho sobre "só segurar"**, em moeda e líquido de taxas (`operacao.ganho_em_moeda`), na operação atual e no total. A variação da quantidade de moeda (`variacao_moeda`) é outra medida, menor, só como detalhe: inclui moeda comprada com o USDT do próprio robô, então não é ganho.
- USDT e BRL aparecem só como `referencia` (cotação pública USDTBRL da Binance, cache de 1 min; se falhar, usa o último valor marcado como velho ou omite o BRL).
- Também: ciclos, taxas pagas (por moeda e em USDT), pior queda desde o pico (gravada pelo motor a cada ~30 s) e indicador "robô ativo/inativo" (sinal de vida dos últimos 90 s).
- Limites: só BTC/USDT por enquanto; com o robô parado, preço e cotação ficam no último valor; nos primeiros ~30 s após iniciar o indicador pode mostrar "inativo".

## Fase 9: notícias e cenários
A cada 4 horas o robô junta velas de 4 h e manchetes (RSS do Investing.com; Cointelegraph Brasil se falhar) e grava um relatório com cenários "se X, então Y". O resumo de 3 linhas aparece no Início (Básico), o completo em Cenário (Avançado) e, uma vez por dia depois das 8h, no Telegram.

- **Quem analisa** (Ajustes): Sem IA (padrão, só regras sobre o gráfico), Gemini (`GEMINI_API_KEY`; no plano gratuito o Google usa o que recebe) ou Anthropic Haiku (`ant auth login` ou `ANTHROPIC_API_KEY`; CLI `ant`: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart. Se o Claude Code avisar que o `/login` dele está expirando, rode `/login` antes, ou ele pode passar a usar este login e cobrar a sua organização Console). Vão só manchetes e preços, nunca saldo ou operação. Se o modelo de `GEMINI_MODEL` estiver lotado, o robô tenta os modelos flash-lite.
- **Stop-Gain:** no Agressivo, se a IA apontar alta e o preço estiver acima do início, o robô propõe subir um degrau (no máximo uma proposta por dia). Só muda com aprovação.
- **Economia:** manchetes de juros, inflação, Fed e ETF dos feeds de economia do Investing.
- As chamadas às duas IAs foram testadas com respostas simuladas, não ao vivo.

**Calendário econômico:** eventos de alto impacto em dólar (Fed, inflação, emprego) da exportação semanal do Forex Factory, guardados por 12 h (1 h depois de uma falha). Se a fonte falhar, entra `backend/news/calendario_fixo.json`, que só tem as reuniões do Fed de 2027 (atualizar uma vez por ano). Os eventos das próximas 48 h vão para o relatório e para a página Cenário, no horário de Brasília. Limite: a fonte só publica a semana atual.

## Fase 10: Bitcoin x Ethereum
`backend/analysis/correlacao.py` usa velas de 4 h dos dois pares: correlação dos retornos em 7, 30 e 90 dias e a razão ETH/BTC contra a média de 90 dias. A 1 desvio-padrão ou mais da média, aponta qual está barato e quanto renderia a troca ida e volta, já com 4 taxas de 0,10%, **se** a razão voltar à média. Aparece em Cenário, entra na pergunta à IA e no gatilho do Stop-Gain. Limites: o ETH é só lido (o robô não opera ETH) e o botão "Adicionar moeda" não foi feito.
