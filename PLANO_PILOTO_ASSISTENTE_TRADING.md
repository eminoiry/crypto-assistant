# Assistente de Investimentos e Grid Trading (Binance)

> **Documento para o Claude Code.** Leia tudo antes de começar. Execute **por fases**, na ordem da seção 12. Ao terminar cada fase, pare, rode os testes e peça aprovação antes de seguir.

---

## 1. Resumo do projeto

Aplicativo com interface gráfica simples que conecta à **Binance**, acompanha velas (candles) e notícias das criptomoedas escolhidas pelo usuário, sugere oportunidades de compra/venda e executa **Grid Trading automatizado** com três estratégias: **Conservador**, **Agressivo** e **SPQVJ**.

**Objetivo central (muito importante):** crescer o capital **na própria moeda** operada. Operar BTC para ter **mais BTC**, ETH para ter **mais ETH**. O objetivo **não** é converter para Dólar ou Real. A interface mostra o valor da carteira em USDT e BRL apenas como **referência visual**; todas as métricas de sucesso são em quantidade da moeda.

## 2. Perfil do usuário e princípios de design

- Usuário é técnico de informática, mas **não é especialista em trading nem em programação avançada**. Tem pouco tempo: explicações curtas e simples, sem jargão desnecessário.
- Código deve ser **legível, comentado em português e simples de manter**. Preferir clareza a sofisticação.
- Interface **minimalista estilo Apple**: cantos arredondados, bastante espaço em branco, botões grandes posicionados de forma ergonômica e com propósito (ação principal sempre no mesmo lugar, ao alcance do polegar/mouse).
- Dois modos de interface: **Básico** e **Avançado** (seção 7).
- **Segurança em primeiro lugar:** dinheiro real nunca é tocado sem autorização explícita (seção 10).

## 3. Escopo e fora de escopo

**Dentro:** conexão Binance, leitura de velas, notícias, projeção de oportunidades, análise de correlação, grid automatizado (3 estratégias), simulação (paper trading), painel de carteira, notificações.

**Fora (por enquanto):** conversão de lucro para moeda fiduciária, outras corretoras, futuros/alavancagem, app mobile nativo, multiusuário.

## 4. Stack sugerida

Podem ser ajustadas se o Claude Code justificar de forma simples.

| Camada | Sugestão | Motivo |
|---|---|---|
| Backend / robô | Python 3.11+ (asyncio) | Simples, ótimas bibliotecas de cripto |
| Binance | `python-binance` ou `ccxt`; WebSocket para velas | Tempo real |
| API interna | FastAPI | Conecta robô e interface |
| Interface | Web local (React + Vite + Tailwind) | Visual moderno, cantos arredondados fáceis |
| Banco de dados | SQLite | Sem instalação, suficiente |
| Notícias | Investing.com (seção de cripto) como fonte principal, via RSS/leitura de páginas + análise por LLM (API da Anthropic) | Resumo e sentimento |
| Telegram | Biblioteca `python-telegram-bot` (ou `aiogram`), em modo *long polling* | Funciona no PC de casa, sem IP público |
| Testes | pytest | Obrigatório no motor de grid |
| Config/segredos | arquivo `.env` (nunca no Git) | Segurança |

## 5. Arquitetura

```
/projeto
  /backend
    /exchange      -> conexão Binance (real) + exchange simulada (paper)
    /market        -> velas, WebSocket, indicadores
    /news          -> coleta e análise de notícias
    /analysis      -> correlação e projeção de oportunidades
    /strategies    -> grid_base, conservador, agressivo, spqvj
    /engine        -> orquestrador do robô, máquina de estados
    /portfolio     -> saldos e conversão USDT/BRL (somente exibição)
    /notifications -> alertas e pedidos de aprovação
    /db            -> modelos e migrações SQLite
    /api           -> rotas FastAPI
  /frontend        -> interface (modo básico/avançado)
  /tests
  .env.example
  README.md
```

**Regra de ouro de arquitetura:** o motor de estratégias fala com uma **interface de exchange** única. Existem duas implementações: `PaperExchange` (simulada) e `BinanceExchange` (real). Trocar uma pela outra não muda a lógica das estratégias.

## 6. Módulos funcionais

### 6.1 Conexão com a Binance
- Ler saldos, preços, regras de cada par (tamanho mínimo de ordem, passo de preço/quantidade) e criar/cancelar ordens.
- Começar sempre pela **Testnet da Binance** e/ou `PaperExchange`.
- Tratar limites de requisição, quedas de conexão e reconexão automática do WebSocket.

### 6.2 Leitura constante de velas
- **Moedas iniciais: BTC e ETH**, negociadas nos pares **BTC/USDT e ETH/USDT** (são correlativas). Um botão **Adicionar moeda** lista os pares em USDT disponíveis na Binance para o usuário incluir outras.
- Usuário escolhe quais pares acompanhar.
- Assinar velas por WebSocket em vários intervalos (1m, 15m, 1h, 4h, 1d) e guardar histórico no banco.
- Calcular indicadores simples (média móvel, RSI, volatilidade/ATR, suporte e resistência por topos/fundos recentes).

### 6.3 Notícias e projeção de oportunidade
- **Fonte principal definida pelo usuário: seção de notícias de criptomoedas do Investing.com** (em **português**). Ela traz boa cobertura de contexto e de eventos macro.
- Ordem de tentativa para coletar: (1) feed RSS ou API oficial, se existir; (2) leitura das páginas de listagem de notícias com intervalo respeitoso entre acessos (ex.: a cada 10-15 min, com cache), identificação clara do programa e respeito ao `robots.txt` e aos termos de uso do site; (3) se o site bloquear ou mudar o formato, **avisar o usuário** em vez de insistir.
- **Alternativa aceita pelo usuário: TradingView**, somente se houver RSS ou outra forma permitida de ler as notícias. Ainda **não foi confirmado** que o TradingView ofereça RSS público de notícias (a documentação dele trata RSS como algo que o desenvolvedor conecta, não que ele publica). O Claude Code deve verificar isso na fase 9 e, se não houver, **não fazer raspagem agressiva**: usar um feed RSS de outro veículo de cripto, de preferência em português, e avisar o usuário.
- Criar a coleta como **módulo de fonte plugável** (`/news/sources/investing.py`), para o usuário poder adicionar outras fontes depois sem mexer no resto. Se a fonte falhar, o relatório de cenários deve dizer "notícias indisponíveis agora" e seguir só com velas.
- Guardar no banco apenas título, resumo, link, data e fonte (sem copiar o texto completo das matérias). Sempre mostrar o link original no relatório.
- Coletar notícias recentes das moedas selecionadas e eventos macro (decisões de juros do Fed, inflação/CPI, fluxo de ETFs).
- Usar IA para: resumir, classificar sentimento (positivo/neutro/negativo) e identificar eventos agendados.
- Cruzar **velas + notícias + calendário de eventos** e gerar um **relatório de cenários**, no estilo do exemplo abaixo.

**Exemplo de saída desejada** (ilustrativo, os números abaixo são apenas um exemplo do usuário, não dados reais):

> **Semana 4–11/dez.** Mercado em "espera tensa".
> **4–8/dez:** tendência de lateralização entre US$ 50.000–55.000. Piso crítico em US$ 50.000; se romper com força no fim de semana (menor liquidez), alvo de US$ 46.000–48.000.
> **9–10/dez:** decisão de juros do Fed (quarta) e CPI (quinta) = alta volatilidade.
> **Cenário otimista:** alívio nos juros/inflação comportada → repique até US$ 58.000–60.000.
> **Cenário pessimista:** tom duro do Fed e saídas de ETFs → baixa continua.

Requisitos desse relatório:
- Sempre mostrar **cenários com condições** ("se X, então Y"), nunca uma previsão única.
- Mostrar **nível de confiança** e **quais fontes** embasaram.
- Sugerir **qual estratégia de grid combina melhor** com o cenário (ex.: lateral → Conservador; alta consistente → SPQVJ).
- Ser uma **ferramenta de apoio à decisão**, nunca prometer resultado. Incluir aviso visível: "Não é recomendação financeira; não há estratégia perfeita".
- O usuário decide. Nada é executado por causa do relatório sem ação do usuário.

### 6.4 Correlação entre moedas
- Calcular correlação (ex.: BTC x ETH) em janelas diferentes, além da **razão de preço** entre elas e seu desvio da média histórica.
- Indicar qual moeda está **relativamente mais barata** (mais vale comprar) e qual está **relativamente mais cara** (mais vale vender), explicando de forma simples.
- Alimenta: (a) o relatório de oportunidades e (b) a decisão de subir o stop-gain no modo Agressivo.
- Como o objetivo é **crescer em moeda**, apresentar também a análise em termos de "trocar X por Y para ter mais unidades no final".

### 6.5 Painel de carteira
- Mostrar saldo por moeda, e o valor total convertido para **USDT** e **BRL** (cotação via API pública; atualização periódica).
- **Destaque visual principal = quantidade de moeda** e sua evolução (ex.: "+0,0042 BTC desde o início"). USDT/BRL em tamanho secundário, com rótulo "referência".

## 7. Interface (modo Básico e Avançado)

**Estilo:** minimalista, estilo Apple, cantos arredondados, sombras suaves, tipografia limpa, tema claro/escuro, animações discretas. Botão de ação principal grande e sempre no mesmo lugar (ex.: parte inferior central). Ações destrutivas (parar tudo, vender) exigem confirmação clara.

**Modo Básico**
- Tela única: carteira, moeda escolhida, resumo do cenário do dia em 3 linhas, e um botão grande **Iniciar operação**.
- Escolha da estratégia com 3 cartões: Conservador, Agressivo, SPQVJ, cada um com explicação de uma linha.
- Valores padrão seguros pré-preenchidos. Notificações simples ("Preciso da sua aprovação").

**Modo Avançado**
- Gráfico de velas com as ordens e o ponto zero desenhados, painel de correlação, relatório completo de notícias/cenários, logs, histórico de operações, parâmetros finos do grid (espaçamento, quantidade por ordem, stops), e alternância entre simulação e real.

**Notificações:** dois canais, **dentro do app** (central de avisos com botões de aprovar/recusar) e **bot de Telegram**. A camada de notificações é única e separada: o robô gera o evento e cada canal o entrega, para ser fácil adicionar outros depois (ex.: e-mail).

**Bot de Telegram (eventos):**
- Eventos enviados: operação iniciada; ordem executada; stop-gain ou stop-loss atingido; reposicionamento do SPQVJ e troca de modo (SPQVJ → Conservador); pedido de aprovação (ex.: subir o stop-gain no Agressivo); robô ficou offline ou voltou; falha de conexão/API da Binance; saldo de BNB baixo para taxas; resumo diário opcional do cenário de mercado.
- Mensagens **curtas e em português**, com moeda, valor e o que o usuário precisa fazer (se precisar fazer algo). Nada de textos longos.
- Níveis de aviso: **crítico** (stop-loss, robô offline, erro de API), **importante** (stop-gain, pedido de aprovação) e **informativo** (ordem executada). O usuário escolhe no app quais níveis recebe no Telegram.
- Configuração simples: o usuário cria o bot com o @BotFather, cola o token no app/`.env`, e o app mostra um passo a passo para vincular o chat dele.
- **Segurança do bot** (obrigatório): o robô só responde ao **chat ID autorizado do usuário** e ignora qualquer outra pessoa; o token fica no `.env` e nunca em logs ou Git; nenhuma chave da Binance, saldo detalhado ou dado sensível é enviado no Telegram além do necessário para o aviso.
- **Botões no Telegram:** por padrão, o Telegram só **avisa** e abre o app. Botões de ação direta (ex.: aprovar subida de stop-gain) dependem da decisão do gatilho D (seção 13). Ações que vendem moeda nunca são executadas só com um toque.

**Telas mínimas:** Início/Carteira, Operação (grid ao vivo), Análise (notícias e correlação), Histórico, Configurações (chaves, moedas, notificações).

## 8. Motor de Grid Trading

### 8.1 Conceitos
- **Ponto zero (P0):** preço no momento em que o usuário clica em **Iniciar operação**.
- **Degraus:** pontos `+1, +2, +3` acima e `-1, -2, -3` abaixo de P0. O espaçamento é um parâmetro (**padrão: 5% entre degraus, em campo editável na interface**; espaçamento por ATR fica como opção futura). O espaçamento mínimo deve cobrir as taxas de ida e volta com folga (ver seção 9.1).
- **Quantidade de trabalho:** o usuário informa a quantia X da moeda (ex.: BTC) que o robô pode usar.
- **Stop-loss (SL)** e **Stop-gain (SG):** definidos a partir de P0 (ex.: SL abaixo do degrau -3, SG acima do +3; valores configuráveis).

### 8.2 Estrutura padrão (3+3)
Ao iniciar: colocar **3 ordens de venda** acima (+1, +2, +3) e **3 ordens de compra** abaixo (-1, -2, -3), mais SL e SG. Quando uma ordem executa, o robô coloca a ordem oposta no degrau vizinho para capturar a diferença. O ganho deve ser contabilizado **em quantidade da moeda** (ex.: vendeu em +1, recomprou em P0 → sobrou mais moeda).

### 8.3 Estratégia CONSERVADORA
- SL e SG **fixos** durante toda a operação.
- Foco: **preservar capital** (em moeda).
- Se SL ou SG for atingido, aplica o comportamento da seção 8.7.

### 8.4 Estratégia AGRESSIVA
- **SL sobe um degrau a cada marco de ganho** (ao atingir +1, SL sobe; ao atingir +2, sobe de novo, e assim por diante), travando lucro e reduzindo perda possível.
- **SG pode subir** quando a análise de notícias e correlação indicar padrão favorável. **Nunca sobe sozinho:** o robô **notifica o usuário** explicando o motivo e só aplica se ele **aprovar**.
- O SL nunca desce.

### 8.5 Estratégia SPQVJ ("Só Paro Quando Ver Jesus")
Apelido: *modo engata a 5ª e vai embora*. Indicada para **alta constante e sustentada**.

Funcionamento:
1. Posiciona **somente 2 ordens de compra** abaixo de P0 (`-1` e `-2`) na Binance. Não coloca ordens de venda acima.
2. Mantém uma **ordem-fantasma acima** (ex.: no degrau `+1`). Ela **existe só no sistema**, não na Binance.
3. Sempre que o preço **toca a ordem-fantasma**, o robô **reposiciona as ordens de compra para cima**, seguindo a subida (novo `-1` e `-2` relativos ao novo patamar), e avança a ordem-fantasma para o próximo degrau acima.
4. **Gatilho de parada:** se o preço **tocar a ordem de compra `-2`**, o modo SPQVJ termina e o sistema **volta automaticamente ao modo Conservador**, tratando o **preço atual como novo ponto zero** e montando a grade 3+3 padrão ali.
5. Notificar o usuário em cada reposicionamento relevante e na troca para Conservador.

Ideia: aproveitar toda a subida e, quando o movimento perder força, voltar a uma grade protegida no novo patamar.

> **Decisões do usuário sobre o SPQVJ:** se a ordem `-1` executar, **não é problema**: indica uma pequena queda e a compra fica mantida. Só quando o preço chegar à `-2` o modo se desarma e volta ao Conservador. Para reposicionar as ordens de compra, usar o método mais simples e seguro: **cancelar as antigas e criar as novas**, confirmando o cancelamento antes de criar (nunca deixar ordens duplicadas).

### 8.6 Máquina de estados (resumo)
`PARADO → INICIANDO → OPERANDO(modo) → [TROCA_DE_MODO] → ENCERRANDO → PARADO`
- Estado persistido no banco, para o robô **retomar corretamente após reinício**, reconciliando com as ordens abertas na Binance.
- Toda ordem tem origem registrada (qual estratégia, qual degrau).

### 8.7 O que acontece quando o Stop-Gain ou o Stop-Loss é atingido

**Stop-Gain (SG) atingido**
- O robô encerra a operação, cancela ordens pendentes e notifica o usuário.
- No painel existe um **botão ativável: "Converter lucro para USDT"** (desligado por padrão). Se estiver ligado, o robô vende **somente o lucro** (o que ultrapassou a quantia inicial de moeda, ou seja, a diferença entre o ponto zero e o SG). A **quantia inicial continua intacta, na moeda**.
- Se estiver desligado, nada é vendido e o lucro fica na moeda.
- Antes de implementar, o Claude Code deve mostrar ao usuário um exemplo numérico de como o "lucro" é calculado em moeda, para aprovação.

**Stop-Loss (SL) atingido**
- O robô **não vende nada sozinho**. Ele cancela as ordens pendentes, **pausa a operação** e envia uma **notificação dentro do app** avisando que o Stop-Loss foi ativado.
- O usuário decide pelos botões: **manter a moeda**, **vender para USDT** ou **reiniciar a grade** em um novo ponto zero.
- Enquanto espera a decisão, o robô fica parado e não cria ordens novas.

## 9. Taxas e contabilidade em moeda

### 9.1 Taxas da Binance (correção importante)
**Comprar e vender dentro da Binance TEM taxa**, não só a conversão para moeda fiduciária (FIAT). Na Binance global, a taxa padrão do mercado à vista (spot) é de **0,10% por operação** (tanto para ordem "maker" quanto "taker"), e cai para cerca de **0,075% se a taxa for paga em BNB** (desconto de 25% enquanto a Binance mantiver a regra). Contas com mais volume mensal (níveis VIP) pagam menos. Há promoções de taxa zero em alguns pares, mas elas mudam e **não devem ser assumidas**.

Regras para o robô:
0. As negociações serão sempre em **pares USDT** (decisão do usuário), mesmo que isso custe mais em taxas do que outras opções. As taxas continuam valendo e devem ser calculadas normalmente.
1. **Nunca fixar a taxa no código.** Ler a taxa real da conta pela API da Binance (consultas de taxa de negociação por par e de comissão da conta, além do estado do desconto em BNB; o Claude Code deve confirmar os endpoints atuais na documentação oficial) e atualizar periodicamente. A chave de API só precisa de permissão de leitura para isso.
2. **Cada ciclo de grid (compra + venda) paga a taxa duas vezes** (~0,20% com a taxa padrão, ~0,15% com BNB). O espaçamento entre degraus precisa ser **bem maior** que isso. O robô deve **bloquear ou avisar** se o espaçamento escolhido não deixar margem de lucro depois das taxas.
3. **Taxa em moeda importa para o objetivo de crescer em moeda:** se a taxa for descontada da própria moeda negociada (ex.: BTC), a quantidade final diminui. Se for paga em BNB, é preciso manter um pequeno saldo de BNB e **avisar o usuário quando estiver acabando**. Decidir com o usuário qual opção usar (seção 13).
4. Ordens limite (as do grid) normalmente são "maker", então confirmar qual taxa de fato foi cobrada em cada execução.
5. A conversão para BRL/USDT exibida no painel é só referência. Se o usuário usar a função "Converter" da Binance ou vender para BRL, existem custos próprios (spread/taxas), fora do robô.
6. Mostrar no painel o **total de taxas pagas** no período.

> Observação: a Binance.US (versão dos EUA, outra empresa) tem taxas diferentes e não se aplica ao Brasil. O Claude Code deve confirmar as taxas na própria conta do usuário e na página oficial de taxas da Binance.

### 9.2 Contabilidade

- Registrar cada operação com: moeda, quantidade, preço, taxa (valor e em qual moeda foi paga), degrau e estratégia.
- Métrica principal: **variação da quantidade da moeda** desde o início da operação, já **descontando taxas**.
- Métricas secundárias: valor equivalente em USDT/BRL (só referência), nº de ciclos completos, pior queda no período.
- Comparar com **"apenas segurar a moeda"** (buy & hold) para o usuário ver se o robô realmente está ganhando.

## 10. Segurança e gestão de risco (obrigatório)

1. **Simulação primeiro.** Todo o sistema nasce usando `PaperExchange` com carteira virtual. Modo real só existe depois de testes e é **desativado por padrão**.
2. Ativar modo real exige **confirmação explícita** do usuário, com tela de resumo (moeda, quantia, estratégia, stops) e digitação de uma palavra de confirmação.
3. **Chaves de API da Binance:** apenas permissões de **leitura e trade**. **Nunca** habilitar saque (withdraw). Restringir por IP se possível. Guardar em `.env` ou cofre do sistema; nunca no código, nunca em logs, nunca no Git.
4. **Limites de proteção:** valor máximo por operação, número máximo de ordens, e **botão de emergência** que cancela ordens abertas e para o robô.
5. Validar toda ordem contra as regras do par (quantidade mínima, passo, valor mínimo).
6. Se a conexão cair ou os dados ficarem desatualizados, o robô **para de criar ordens novas** e avisa.
7. Mostrar sempre avisos honestos: grid trading **perde em tendências fortes de queda**; o robô não garante lucro; criptomoedas são de alto risco.
8. **Telegram:** só o chat ID autorizado é atendido; o token é segredo; a falha do Telegram **nunca** pode derrubar ou travar o robô (o aviso é secundário em relação à operação). Se o Telegram estiver fora do ar, o aviso continua no app.

## 11. Testes

- **Motor de grid:** testes unitários cobrindo cada estratégia, incluindo a transição SPQVJ → Conservador, subida do SL no Agressivo, e ordens parcialmente executadas.
- **Backtest simples:** rodar as estratégias sobre velas históricas e gerar relatório em moeda.
- **Simulação em tempo real (paper)** por um período antes de qualquer uso real.
- Testes de reconexão e recuperação de estado após reinício.

## 12. Fases de execução (para o Claude Code)

Cada fase termina com: código funcionando, testes passando, README atualizado e **parada para aprovação**.

1. **Base do projeto:** estrutura de pastas, ambiente, `.env.example`, banco SQLite, README.
2. **Exchange abstrata + PaperExchange:** carteira virtual, ordens simuladas, regras de par.
   - 🔔 **PERGUNTAR ANTES DE COMEÇAR (gatilho A):** taxa em BNB ou na própria moeda?
3. **Velas e dados de mercado:** WebSocket, histórico, indicadores.
4. **Motor de grid base + estratégia Conservadora** com testes e backtest.
   - 🔔 **PERGUNTAR ANTES DE IMPLEMENTAR O STOP-GAIN (gatilho B):** confirmar o exemplo numérico do "lucro" para o botão de conversão.
5. **Estratégia Agressiva** (incluindo fluxo de notificação/aprovação do SG) e **camada de notificações com os dois canais: app e bot de Telegram**.
   - 🔔 **PERGUNTAR ANTES DE IMPLEMENTAR OS BOTÕES DO TELEGRAM (gatilho D).**
6. **Estratégia SPQVJ** (com ordem-fantasma e retorno ao Conservador).
7. **Painel de carteira** (moeda em destaque, USDT/BRL como referência).
8. **Interface:** modo Básico primeiro, depois Avançado.
9. **Notícias e projeção de oportunidade** (relatório de cenários).
   - 🔔 **PERGUNTAR ANTES DE ESCOLHER A FONTE DE RESERVA (gatilho C):** só se o TradingView não tiver RSS utilizável.
10. **Correlação entre moedas** e integração com Agressivo e relatório.
11. **BinanceExchange (Testnet)** e testes de ponta a ponta.
   - 🔔 **Reconfirmar o gatilho A** com os dados reais da conta (nível de taxa e estado do desconto em BNB lidos pela API).
12. **Revisão de segurança** e, somente se o usuário autorizar, liberar modo real com limites baixos.

## 13. Decisões do usuário e pontos ainda abertos

### Decisões já tomadas
| Tema | Decisão |
|---|---|
| Venda para USDT | Botão ativável no painel; vende **só o lucro** no SG. No SL o robô só **notifica** e o usuário decide (seção 8.7) |
| Espaçamento entre degraus | **5% como padrão**, campo editável |
| Moedas iniciais | **BTC e ETH**, com botão **Adicionar moeda** |
| Notícias | Investing.com (cripto) em **português**; TradingView como alternativa se houver RSS (a verificar) |
| Notificações | **Dentro do app e por bot de Telegram** (eventos) |
| SPQVJ | Ordem `-1` executada é normal; `-2` desarma e volta ao Conservador. Reposicionar = cancelar e recriar |
| Onde roda | **No PC do usuário** no início; depois pode migrar para servidor |
| Pares | Sempre em **USDT** |

### Cuidados para rodar no PC (e depois em servidor)
- Configuração por `.env`, sem caminhos fixos do Windows/macOS/Linux, para a migração ser simples (Docker é opcional).
- O robô só protege a operação **enquanto estiver ligado**. Se o PC desligar, hibernar ou perder internet, o robô deve **detectar ao voltar**, reconciliar com as ordens abertas na Binance e **avisar o usuário**. Mostrar no painel um indicador "robô ativo / inativo".
- Como o SL é monitorado pelo robô (e não por uma ordem na Binance), o plano deve **avisar claramente** que sem o robô ligado não existe proteção de SL. O Claude Code pode sugerir uma proteção extra opcional (ordem stop real na Binance), mas **só implementar se o usuário aprovar**.

### Pontos que serão esclarecidos durante a execução (gatilhos de pergunta)

O usuário decidiu responder a estes quatro pontos **durante o projeto**. O Claude Code **não deve assumir resposta nem seguir sem perguntar** quando chegar o momento. Deve parar, explicar em poucas linhas e simples, dar as opções e esperar.

| Gatilho | Quando perguntar | Pergunta |
|---|---|---|
| **A. Taxa** | Início da fase 2 (e reconfirmar na fase 11) | A taxa será paga em **BNB** (menor custo, exige manter saldo de BNB) ou **descontada da própria moeda** negociada (não exige BNB, mas reduz a quantidade final)? Mostrar o impacto de cada opção em um exemplo simples. |
| **B. Lucro do Stop-Gain** | Antes de implementar o SG, na fase 4 | Mostrar um exemplo numérico de como o "lucro" é calculado em moeda (ex.: começou com X, terminou com Y, lucro = Y − X, e só isso é vendido se o botão estiver ligado) e pedir confirmação. |
| **C. Fonte de notícias de reserva** | Fase 9, só se o TradingView não oferecer RSS utilizável | Qual feed de reserva usar? Sugerir 2 ou 3 opções de veículos de cripto com RSS, de preferência em português. |
| **D. Botões no Telegram** | Fase 5, antes de implementar | O Telegram deve apenas **avisar**, ou também permitir **aprovar ações de baixo risco** por botão (ex.: aprovar subida de stop-gain, pausar o robô)? Ações que vendem moeda ficam sempre fora, só no app. |

Regra geral: enquanto um gatilho não for respondido, usar **uma configuração provisória segura** (taxa descontada da moeda, lucro = saldo final − saldo inicial sem venda automática, e Telegram **só avisando**, sem botões de ação) e **registrar que é provisória**.

## 14. Instruções finais ao Claude Code

- Comece lendo este documento inteiro e **responda com um plano curto** antes de escrever código e, ao chegar em cada 🔔 das fases, siga os gatilhos de pergunta da seção 13.
- Explique decisões em linguagem simples, em poucas linhas.
- Nunca ative modo real, nunca peça ou grave chaves reais em arquivos versionados.
- Se algo for ambíguo, **pergunte** em vez de assumir.
