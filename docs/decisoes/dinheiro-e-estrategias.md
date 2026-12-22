# Decisões: Dinheiro e estratégias

Índice: [DECISIONS.md](../../DECISIONS.md)

### D-001 · Taxa descontada da moeda recebida · vigente

- **Decisão:** Taxa na própria moeda (0,10% na simulação). Sem BNB.
- **O convencional seria:** Pagar em BNB, com desconto.
- **Por quê:** motivo não dito
- **Onde:** backend/engine/robo.py `TAXA_PAPER`; backend/exchange/paper.py
- **Não fazer:** Não exigir saldo de BNB. Reconfirmar a taxa real na Fase 12 (a Testnet mostra 0%).
- **Origem:** 2026-12-09, Fase 1 (gatilho A). Na Fase 11 a pergunta foi refeita e ficou sem resposta: vale a escolha original.

### D-002 · Lucro = patrimônio final − inicial, em moeda · vigente

- **Decisão:** "Converter lucro" só vende se o lucro for positivo (regra completa: D-006). Sempre mostrar a comparação com "só segurar" (o cálculo continua; o rótulo saiu do cartão, D-016). Alta forte que deixe o grid atrás gera aviso sugerindo SPQVJ (D-023).
- **O convencional seria:** Contar só a moeda extra dos ciclos concluídos.
- **Por quê:** motivo não dito (opção recomendada, mais o aviso)
- **Onde:** backend/strategies/grid_base.py `_avisar_alta_forte`, `patrimonio_em_moeda`
- **Não fazer:** Não chamar de lucro só o ganho dos ciclos. Não esconder lucro negativo.
- **Origem:** 2026-12-09, Fase 4 (gatilho B)

### D-003 · Converter desligado: nada é vendido nem recomprado sozinho · vigente

- **Decisão:** No Stop-Gain os saldos ficam como estão. O app mostra cartão de decisão: manter, recomprar a mercado, recomprar limite ou reiniciar, com custo e moeda resultante. Recompra usa só USDT gerado pelas vendas do robô.
- **O convencional seria:** Recompra automática.
- **Por quê:** motivo não dito (opção recomendada; o cartão foi ideia do usuário)
- **Onde:** grid_base.py `opcoes_decisao`, `decidir`
- **Não fazer:** Não executar nada sem confirmação. Não usar o USDT original na recompra.
- **Origem:** 2026-12-09, Fase 4

### D-004 · USDT reservado informado pelo usuário · vigente

- **Decisão:** Campo pré-preenchido com BTC × preço, editável. O robô não toca no resto do USDT, recusa o início se faltar e nunca vende moeda para completar. O usuário pediu conferir o saldo real antes de **cada ordem**; o código confere o saldo da conta no início e, depois, o USDT do próprio robô (`_quote_livre`).
- **O convencional seria:** Usar o USDT que já está na conta (era o recomendado).
- **Por quê:** motivo não dito
- **Onde:** grid_base.py `iniciar`; backend/api/leitura.py `sugestao_usdt`
- **Não fazer:** Não usar USDT fora da reserva (exceto o aporte da D-012, avisado antes).
- **Origem:** 2026-12-09, Fase 4

### D-005 · Reiniciar não zera o acumulado · vigente

- **Decisão:** "Operação atual" e "total acumulado" são separados. Reiniciar e a troca SPQVJ → Conservador mantêm histórico, ciclos, taxas e a comparação com só segurar.
- **O convencional seria:** Zerar tudo ao reiniciar.
- **Por quê:** motivo não dito
- **Onde:** grid_base.py `base_total0`, `quote_total0`
- **Não fazer:** Não recriar o ponto de partida total.
- **Origem:** 2026-12-09, Fase 4 (condição de aprovação)

### D-006 · Converter lucro exige operação E total positivos · vigente

- **Decisão:** Vende o menor dos dois. Bloqueado: o cartão mostra os dois e oferece "Vender mesmo assim" com confirmação. O robô nunca vende sozinho contra a regra.
- **O convencional seria:** Olhar só a operação atual.
- **Por quê:** motivo não dito (opção recomendada; "Vender mesmo assim" foi ideia do usuário)
- **Onde:** grid_base.py `_stop_gain`, `opcao_vender_mesmo_assim`, `vender_mesmo_assim`
- **Não fazer:** Não vender sozinho. Não passar da moeda que o robô tem.
- **Origem:** 2026-12-10, Fase 5

### D-007 · Pausar cancela ordens; retomar recria · vigente

- **Decisão:** Pausa cancela as ordens da grade. Durante a pausa os stops **continuam vigiando** (e encerram a operação se tocados), **mas nada é vendido nem comprado**: nem o lucro, com "Converter lucro" ligado. Execução parcial gera a ordem oposta, pendente.
- **Exceções (comportamento do código, só para o que o usuário pediu na tela):** a recompra limite, fora da grade, não é cancelada pela pausa e pode executar; os botões do cartão de decisão continuam agindo.
- **O convencional seria:** Deixar ordens abertas na pausa.
- **Por quê:** motivo não dito (opção recomendada)
- **Onde:** grid_base.py `pausar`, `recolher`, `_stop_gain`; efeito de cada stop em [motor](../arquitetura/motor.md#stop-loss-e-stop-gain)
- **Não fazer:** Não desligar os stops na pausa. Não deixar um stop vender com o robô pausado.
- **Origem:** 2026-12-10, Fase 5

### D-008 · Grade de 1%, configurável · vigente

- **Decisão:** Padrão 1% entre degraus, campo editável. Vale também no SPQVJ.
- **O convencional seria:** Plano original: 5%. No SPQVJ, o recomendado era espaçamento próprio de 5%.
- **Por quê:** "por enquanto vamos seguir com 1%, mas mantendo o plano de ter a porcentagem configurável", depois do [experimento de 4 grades](../../HISTORY.md#simulação-no-servidor-12-10-a-12-14). No SPQVJ: motivo não dito.
- **Onde:** backend/config.py `grid_espaco` (`GRID_ESPACO`); campo na tela "Iniciar operação"
- **Não fazer:** Não fixar o espaço no código. É um único período de dados: não tratar como comprovado.
- **Origem:** 2026-12-14, na aprovação da Fase 5; SPQVJ na Fase 6

### D-009 · Stop-Loss e Stop-Gain a 4 degraus · vigente

- **Decisão:** Os stops do Conservador (e o ponto de partida do Agressivo) ficam em degraus (um além dos 3), não em percentual próprio. A 1% ficam a ~4% do início.
- **O convencional seria:** Percentual próprio (ex.: 5%), que era o recomendado.
- **Por quê:** motivo não dito
- **Onde:** grid_base.py `iniciar` (`sl`, `sg`)
- **Não fazer:** Não trocar por percentual fixo sem perguntar.
- **Origem:** 2026-12-14, Fase 6

### D-010 · SPQVJ sem Stop-Loss nem Stop-Gain · vigente

- **Decisão:** A proteção é o gatilho do degrau -2, que troca para Conservador.
- **O convencional seria:** Toda estratégia com stops.
- **Por quê:** motivo não dito (opção recomendada)
- **Onde:** backend/strategies/spqvj.py `Spqvj._montar_grade` (`sl` zero, `sg` = `SEM_LIMITE`)
- **Não fazer:** Não criar stops no SPQVJ.
- **Origem:** 2026-12-14, Fase 6

### D-011 · Objetivo: crescer em moeda · vigente

- **Decisão:** O critério de qualquer escolha de estratégia é aumentar a quantidade de BTC.
- **O convencional seria:** Medir ganho em dólar ou real.
- **Por quê:** "a intenção do trade é para crescer em moeda"
- **Onde:** backend/portfolio/painel.py; plano, seções 1 e 9.2
- **Não fazer:** Não usar USDT/BRL como métrica principal (são só referência).
- **Origem:** 2026-12-11, Fase 5 (reforça o plano)

### D-012 · Aporte na segunda operação · vigente

- **Decisão:** Se a nova operação pedir mais do que o robô tem, a diferença sai da conta e conta como capital investido (não vira lucro). A tela avisa antes. "Vender" não mexe na moeda que sobrou de antes.
- **O convencional seria:** Recusar. Era o que a auditoria recomendava antes; a pergunta final já trazia "Permitir aporte" como opção **recomendada**, porque só recusar impediria nova operação depois de Stop-Loss + "Vender".
- **Por quê:** motivo não dito (escolheu a opção recomendada)
- **Onde:** grid_base.py `iniciar` (`parada`), `_a_vender`; leitura.py `aporte`; frontend/src/Iniciar.jsx
- **Não fazer:** Não contar aporte como lucro. Não aportar sem aviso na tela.
- **Origem:** 2026-12-22, Fase 11.1

### D-035 · Queda no meio do início: continuar o início · vigente

- **Decisão:** Ao voltar, o robô cria as ordens que faltaram. Se alguma executou sem ele saber, conta, pausa e avisa.
- **O convencional seria:** Desfazer o início (era o que acontecia, e o saldo podia ficar negativo).
- **Por quê:** motivo não dito (opção recomendada; a outra era voltar pausado)
- **Onde:** grid_base.py `iniciar`, `_enviar_iniciais`
- **Não fazer:** Não enviar ordem antes de a operação estar salva.
- **Origem:** 2026-12-22, depois da Fase 11.1

### D-036 · Ordem antiga de outro banco: encerrar, avisar e liberar · vigente

- **Decisão:** Ordem do robô com execução anterior ao banco atual: cancela o resto, avisa para conferir o saldo, pausa se houver operação e volta a funcionar.
- **O convencional seria:** Não há (antes o robô ficava sem criar ordens e sem avisar).
- **Por quê:** motivo não dito (opção recomendada)
- **Onde:** binance.py `aplicar`, `_de_antes_deste_banco`
- **Não fazer:** Não liberar por tempo ou número de tentativas: negócio apenas atrasado tem de continuar bloqueando.
- **Origem:** 2026-12-22, depois da Fase 11.1

### D-037 · "Vender mesmo assim" não mexe na moeda parada · vigente

- **Decisão:** "Vender mesmo assim" vende no máximo o BTC da operação atual, mesmo que o lucro mostrado seja maior.
- **O convencional seria:** Vender o lucro inteiro, de qualquer BTC que o robô tenha.
- **Por quê:** motivo não dito (opção recomendada)
- **Onde:** grid_base.py `opcao_vender_mesmo_assim`
- **Não fazer:** Não completar a venda com moeda parada.
- **Origem:** 2026-12-22, depois da Fase 11.1
