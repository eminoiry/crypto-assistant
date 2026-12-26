# Assistente de Investimentos e Grid Trading (Binance)

Objetivo: crescer o capital **na própria moeda** (mais BTC, não mais dólar). Começa **sempre simulado**.
Para agentes de IA, comece por [AGENTS.md](AGENTS.md). Decisões: [DECISIONS.md](DECISIONS.md). Funcionamento: [ARCHITECTURE.md](ARCHITECTURE.md). Plano original: [PLANO_PILOTO_ASSISTENTE_TRADING.md](PLANO_PILOTO_ASSISTENTE_TRADING.md). Status: **Fases 1 a 11 de 12 concluídas, com a auditoria 11.1; a Fase 12 (modo real) não foi autorizada**.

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
- Os quatro gatilhos do plano estão decididos: A é D-001, B é D-002, D é D-022 ([DECISIONS.md](DECISIONS.md)); C (notícias de reserva) é o Cointelegraph Brasil.

## Motor de grid (Fase 4)
- `backend/strategies/grid_base.py` (+ `conservador.py`): grade 3+3 geométrica (1% padrão), sempre 1 ordem por degrau.
  Venda executada → recompra com todo o USDT recebido; compra executada → revende só o necessário para recuperar o USDT (a moeda extra é o lucro).
- Lucro, "Converter lucro", USDT reservado e o que acontece no Stop-Gain e no Stop-Loss: D-002 a D-006 em [DECISIONS.md](DECISIONS.md) e [motor](docs/arquitetura/motor.md#stop-loss-e-stop-gain).
- Backtest (`backend/engine/backtest.py`): velas → caminho O-L-H-C (alta) ou O-H-L-C (baixa); relata em moeda e compara com "só segurar".
- Um grid em alta forte termina com MENOS moeda que só segurar (o app avisa e sugere SPQVJ).

### Limites conhecidos
- O backtest real de 1h (1000 velas, 41 dias) foi substituído pelo [RESULTADOS_BACKTEST.md](RESULTADOS_BACKTEST.md); não tire conclusões dele.

## Condições da aprovação da Fase 4
1. **Operação atual × total acumulado** (feito): `grid.resumo(preco)` devolve os dois. `reiniciar` (e a troca SPQVJ → Conservador) só zera a operação atual; ciclos, taxas e a comparação com "só segurar" continuam acumulando desde a primeira operação.
2. **Backtest em vários períodos** (feito): `python scripts/backtest_periodos.py` → [RESULTADOS_BACKTEST.md](RESULTADOS_BACKTEST.md) (velas de 1 h e grade de 1%, períodos de cerca de 1 ano: alta, queda, lateral; com e sem taxa; parar × reiniciar após SL/SG). Com 1% todas as simulações param em poucos dias; veja a coluna "Terminou" antes de comparar ganhos.
3. **Simulação de ponta a ponta com dados reais** (feita de 10 a 14/12/2026, ver [HISTORY.md](HISTORY.md)). Para repetir:
   Protocolo:
   1. Rode a partir de uma **cópia** da pasta do projeto (novo `.venv` + `pip install -r requirements.txt`), para as mudanças das próximas fases não alterarem o código durante a medição.
   2. Inicie com `caffeinate -i python scripts/rodar_robo.py` (o Mac não dorme sozinho).
   3. Durante a rodada: uma vez, desligue o Wi-Fi por ~5 min; outra vez, pare com Ctrl+C, espere pelo menos 30 min e inicie de novo.
   4. Ao fim, `python scripts/relatorio_simulacao.py` (com o `.env` em modo `paper`, ou com `--db`). **Passa se:** pelo menos 1 `robo_retomado`, 0 buracos nas velas, grade íntegra, nenhum aviso `erro_interno` **e** a linha "Última vela de 1m gravada vs último sinal de vida" do relatório mostrando **OK** (menos de 2 min).
4. **Aviso de alta forte** (feito, no app e no Telegram): uma vez por operação, quando todas as vendas executaram e o grid está atrás de só segurar.

## Fase 5: estratégia Agressiva e notificações

**Agressiva** (`backend/strategies/agressivo.py`): o Stop-Loss sobe um degrau a cada marco (+1, +2, +3) e nunca desce; novo ciclo de operação zera os marcos (os totais não). O Stop-Gain só sobe com **aprovação**: `propor_subida_sg(motivo)` cria um pedido (uma proposta por vez, o SG atual vale até aprovar); ao aprovar, o motor confere que ainda é a mesma operação e que o novo SG está acima do preço e do SG atual. Quem propõe é o relatório de cenários (`propor_sg`; condições nas Fases 9 e 10).

**Pausa:** D-007 em [DECISIONS.md](DECISIONS.md); detalhes em [motor](docs/arquitetura/motor.md#pendentes-e-pausa). Enquanto pausado o mercado pode passar pelos degraus sem executar nada; ao retomar, eles ficam pendentes até o preço voltar. Retomar só no app.

**Portão único de ordens** (`GridBase._colocar`): pausa ou dados de mercado velhos viram ordem "pendente". Antes, uma execução podia criar a ordem oposta mesmo com dados velhos.

**Avisos, comandos e rotas:** [API, tela e avisos](docs/arquitetura/api-e-tela.md).

**Telegram** (HTTP direto com `httpx`, sem biblioteca nova, para manter o projeto simples)
1. Crie o bot com @BotFather e ponha o token em `.env` (`TELEGRAM_BOT_TOKEN`). Nunca cole o token em conversa.
2. Mande `/start` ao bot e rode `python scripts/telegram_chat_id.py`; copie o número para `TELEGRAM_CHAT_ID`.
3. Níveis enviados: padrão crítico + importante (mude no app). O aviso `alta_forte` vai **sempre**.
4. Só o seu chat é atendido (os outros são ignorados sem resposta). O único botão é **Pausar robô**, com confirmação de uso único que vence em 5 min. O token nunca é registrado (erros guardam só o tipo da exceção).
5. Testado de verdade em 10/12/2026 com `python scripts/testar_telegram.py` (envia mensagem real).

**Mapa dos avisos do plano (seção 7)**
| Aviso | Evento | Estado |
|---|---|---|
| Operação iniciada / ordem executada | `operacao_iniciada`, `ordem_executada` | feito (informativo) |
| Stop-gain / stop-loss | `stop_gain`, `stop_loss` | feito |
| Pedido de aprovação do SG | `proposta_sg` | feito (no app; sem botão no Telegram) |
| Robô offline / voltou | `robo_retomado` | só ao voltar; a tela mostra "ativo/inativo" |
| Falha de conexão/API | `feed_sem_dados` (caiu), `feed_reconectou` (só quando volta de verdade, com o tempo fora), `erro_interno` | feito |
| Alta forte | `alta_forte` | feito, sempre no Telegram |
| Saldo de BNB baixo | | N/A (taxa descontada da moeda) |
| Reposicionamento SPQVJ / troca de modo | `spqvj_reposicionou`, `spqvj_para_conservador` | feito |
| Resumo diário do cenário | `resumo_cenario` | pronto (Fase 9) |
| Cartão de decisão, "Vender mesmo assim" na tela | `decidir`, `vender_mesmo_assim` (comandos) | pronto (tela na Fase 8) |

**Telegram fora do ar não perde avisos:** ver [Telegram](docs/arquitetura/api-e-tela.md#telegram-backendnotificationstelegrampy). **Comandos com dados velhos são recusados:** ver [comandos](docs/arquitetura/motor.md#comandos-backendenginecomandospy).

**Interface (Fase 8):** aprovações, cartão de decisão e "Vender mesmo assim" funcionam na tela.

## Fase 6: estratégia SPQVJ ("Só Paro Quando Ver Jesus")
Para alta constante. `backend/strategies/spqvj.py`:
- Só **2 compras reais** (-1 e -2); **nenhuma venda**. A moeda do robô fica parada e sobe com o mercado.
- **Ordem-fantasma** em +1 (só no sistema). Quando o preço a toca, o robô **cancela as compras, confirma o cancelamento e só então cria as novas** mais acima (P0 sobe; em salto grande sobe vários degraus de uma vez). Se o cancelamento falhar (a ordem executou), nada novo é criado e tenta de novo no próximo preço.
- Se o **-1 executar**, a compra fica (queda pequena). Se o preço tocar o **-2**, o SPQVJ acaba e o robô vira **Conservador no preço atual** (novo P0), com a grade 3+3 dimensionada ao que a moeda e o USDT do robô permitem. **O acumulado não zera** (totais, ciclos, taxas e a comparação com "só segurar" continuam).
- Sem moeda/USDT para montar a grade: a operação para e você inicia uma nova quando quiser (aviso crítico `spqvj_sem_saldo`).
- Se a troca for pedida com dados de mercado velhos, ela espera (`troca_pendente`) e acontece no primeiro preço atualizado.
- Espaçamento, stops em degraus e SPQVJ sem stops: D-008 a D-010 em [DECISIONS.md](DECISIONS.md).
- **Riscos conhecidos dessas escolhas** (medidos nos últimos 14 dias, com queda de 21%): a 1%, o SPQVJ ficou ativo ~1 dia antes de desarmar (a 5%, ~2,5 dias), e o SL de 4 degraus a 1% fica perto do ruído do mercado. Falta revisar com dados reais por vários dias.
- Avisos: cada reposicionamento é `informativo` (aparece no app; para receber no Telegram, inclua o nível informativo); a troca para Conservador é `importante`.
- Gravação: depois da troca, o robô é salvo como `conservador`. `backend/strategies/ESTRATEGIAS` mapeia nome → classe.
- A estratégia é escolhida no app, ao iniciar a operação. `python scripts/backtest_spqvj.py` compara SPQVJ x Conservador nos 5 períodos (velas de 1 h: não captam o que acontece dentro da hora).

## Fase 7: painel de carteira (backend)
`backend/portfolio/painel.py` + rota `GET /carteira` (só leitura).
- Número grande na tela: BTC total da carteira (D-016). O lucro (`ganho_em_moeda`) continua sendo o ganho sobre "só segurar", líquido de taxas. A variação da quantidade de moeda (`variacao_moeda`) é outra medida, menor, só como detalhe: inclui moeda comprada com o USDT do próprio robô, então não é ganho.
- USDT e BRL aparecem só como `referencia` (cotação pública USDTBRL da Binance, cache de 1 min; se falhar, usa o último valor marcado como velho ou omite o BRL).
- Também: ciclos, taxas pagas (por moeda e em USDT), pior queda desde o pico (gravada pelo motor a cada ~30 s) e indicador "robô ativo/inativo" (sinal de vida dos últimos 90 s).
- Limites: só BTC/USDT por enquanto; com o robô parado, preço e cotação ficam no último valor; nos primeiros ~30 s após iniciar o indicador pode mostrar "inativo".

## Fase 9: notícias e cenários
A cada 4 horas o robô junta velas de 4 h e manchetes (RSS do Investing.com; Cointelegraph Brasil se falhar) e grava um relatório com cenários "se X, então Y". O resumo de 3 linhas aparece no Início (nos dois modos), o completo em Cenário (Avançado) e, uma vez por dia depois das 8h, no Telegram.

- **Quem analisa** (Ajustes): Sem IA (padrão, só regras sobre o gráfico) ou Gemini (`GEMINI_API_KEY`; no plano gratuito o Google usa o que recebe). Vão só manchetes e preços, nunca saldo ou operação. Se o modelo de `GEMINI_MODEL` estiver lotado, o robô tenta os modelos flash-lite.
- **Stop-Gain:** no Agressivo, se a IA apontar alta, o preço estiver acima do início e o Ethereum confirmar (Fase 10), o robô propõe subir um degrau (no máximo uma proposta por dia). Só muda com aprovação.
- **Economia:** manchetes de juros, inflação, Fed e ETF dos feeds de economia do Investing.
- O Gemini foi testado ao vivo (22/12/2026).

**Calendário econômico:** eventos de alto impacto em dólar (Fed, inflação, emprego) da exportação semanal do Forex Factory, guardados por 12 h (1 h depois de uma falha). Se a fonte falhar, entra `backend/news/calendario_fixo.json`, que só tem as reuniões do Fed de 2027 (atualizar uma vez por ano). Os eventos das próximas 48 h vão para o relatório e para a página Cenário, no horário de Brasília. Limite: a fonte só publica a semana atual.

## Fase 10: Bitcoin x Ethereum
`backend/analysis/correlacao.py` usa velas de 4 h dos dois pares: correlação dos retornos em 7, 30 e 90 dias e a razão ETH/BTC contra a média de 90 dias. A 1 desvio-padrão ou mais da média, aponta qual está barato e quanto renderia a troca ida e volta, já com 4 taxas de 0,10%, **se** a razão voltar à média. Aparece em Cenário, entra na pergunta à IA e no gatilho do Stop-Gain. Limites: o ETH é só lido (o robô não opera ETH) e o botão "Adicionar moeda" não foi feito.

**Proteja o `.env`** (só o seu usuário do Mac lê): `chmod 600 .env`

## Fase 11: Binance Testnet
`backend/exchange/binance.py` é a corretora de testes (dinheiro fictício). O endereço da Testnet é fixo no código: não há caminho para a conta real.

Como ligar:
1. Entre em https://testnet.binance.vision, crie uma chave do tipo HMAC e coloque em `BINANCE_API_KEY` e `BINANCE_API_SECRET` no `.env`.
2. Teste: `python scripts/testar_testnet.py` (lê taxa e saldo, cria e cancela uma ordem, faz uma compra e uma venda mínimas).
3. Para o robô usar a Testnet, mude para `TRADING_MODE=testnet` e reinicie. Ele usa um banco separado (`assistente-testnet.db`).

Como se protege: a cada 3 s pergunta à Binance o que executou; pedido sem resposta nunca é repetido (ele confere antes de criar outro); ordem do robô que ficou sem registro é cancelada; qualquer conta que não bate pausa o robô e avisa. A Testnet é zerada cerca de uma vez por mês: o robô pausa e avisa (ao ligar, se não havia ordem aberta) ([detalhe](docs/arquitetura/corretoras.md#reinício-mensal-da-testnet)).

Diferenças da simulação: preço, velas e gráfico vêm da Testnet (mais instável que o mercado real); ao religar não há repasse das velas perdidas, só a conferência das ordens; a taxa lida da Testnet não é a da sua conta real.

**Testado ao vivo (22/12/2026):** ordens limite e a mercado, grade com execuções parciais, Stop-Gain, Stop-Loss com venda, religar com ordens abertas (normal e à força, com uma compra executada enquanto estava desligado), pausar, retomar e parar tudo. A conta bateu com o robô.

O teste ao vivo mostrou um erro quando compra e venda executavam no mesmo intervalo (o robô parava de criar ordens). Corrigido: cada par volta aos mesmos degraus. A correção foi testada ao vivo (2 compras e 1 venda com o robô desligado).

**Não testado ao vivo:** o reinício mensal da Testnet, e a taxa: a Testnet cobra 0%, então os resultados nela parecem melhores que os reais e o desconto da taxa real não foi testado ao vivo. A taxa segue "na própria moeda" e será conferida na conta real na Fase 12.

## Revisão de risco: Stop-Loss e SPQVJ
Números com espaçamento de 1%.
- **O Stop-Loss não vende.** Cancela as ordens, para e espera você. Enquanto você não decide, a queda continua valendo para o USDT e a moeda parados.
- **O Stop-Loss depende do robô ligado.** Ele não é uma ordem guardada na Binance: com o PC desligado, dormindo ou sem internet, não há proteção. As ordens da grade já enviadas continuam na Binance e podem executar.
- **SPQVJ não tem Stop-Loss nem Stop-Gain.** A proteção é a compra -2 (cerca de 2% abaixo): ao ser tocada, vira Conservador, cujo Stop-Loss fica cerca de 3,9% abaixo do novo preço. Numa queda contínua, o robô só para perto de 6% abaixo do início, depois de ter comprado na descida.
- **Queda em salto** (o preço pula vários degraus) pode executar as compras antes de o robô reagir: ele conta essas execuções, mas não as evita.
- Proteção que sobreviveria ao PC desligado (ordem stop na própria Binance) **não foi feita**; o plano exige sua aprovação antes.

## Fica para a Fase 12
Chave simulação/conta real com palavra de confirmação, limite de valor por operação e a taxa da conta real (inclusive desconto em BNB).


## Rodar na rede de casa (servidor)

Com `APP_SENHA` no `.env`, `python scripts/rodar_robo.py --host 0.0.0.0` abre a tela em `http://ip-do-servidor:8000` e pede a senha (o usuário pode ser qualquer um). `SAUDE_HORAS=1` manda um resumo de hora em hora no Telegram; se ele parar de chegar, o robô ou a internet caiu. Não exponha na internet. Não ligue dois robôs na mesma conta da Testnet nem no mesmo bot.
