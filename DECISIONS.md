# Decisões do usuário

Só o que foge do convencional ou define o robô. A palavra mais recente vence, também sobre o [plano](PLANO_PILOTO_ASSISTENTE_TRADING.md) original. Detalhe no link. Datas em UTC, como no histórico da conversa. "Motivo não dito" = o usuário escolheu sem explicar: não invente um.

| ID | Decisão | Status | Detalhe |
|---|---|---|---|
| D-001 | Taxa descontada da moeda recebida | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-002 | Lucro = patrimônio final − inicial, em moeda | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-003 | Converter desligado: nada é vendido nem recomprado sozinho | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-004 | USDT reservado informado pelo usuário | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-005 | Reiniciar não zera o acumulado | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-006 | Converter lucro exige operação E total positivos | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-007 | Pausar cancela ordens; stops vigiam, mas nada é vendido nem comprado; retomar recria | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-008 | Grade de 1%, configurável | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-009 | Stop-Loss e Stop-Gain a 4 degraus | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-010 | SPQVJ sem Stop-Loss nem Stop-Gain | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-011 | Objetivo: crescer em moeda | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-012 | Aporte na segunda operação | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-013 | Gráfico de velas obrigatório; indicadores só no Avançado | vigente | [interface](docs/decisoes/interface.md) |
| D-014 | Poucos itens no Básico, mais no Avançado; animação com propósito | vigente | [interface](docs/decisoes/interface.md) |
| D-015 | Início denso e sem buracos | vigente | [interface](docs/decisoes/interface.md) |
| D-016 | Cartão "Saldo total" no padrão exchange | vigente | [interface](docs/decisoes/interface.md) |
| D-017 | "Parar tudo" translúcido com contorno vermelho | vigente | [interface](docs/decisoes/interface.md) |
| D-018 | Cenário do dia nos dois modos; sem cartão "Últimos avisos" | vigente | [interface](docs/decisoes/interface.md) |
| D-019 | Regras dos toasts | vigente | [interface](docs/decisoes/interface.md) |
| D-020 | Cenário: estratégia primeiro | vigente | [interface](docs/decisoes/interface.md) |
| D-021 | Vela mostra data e fuso | vigente | [interface](docs/decisoes/interface.md) |
| D-022 | Telegram só avisa, com um botão: "Pausar robô" | vigente | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-023 | Aviso de alta forte durante a operação, sempre no Telegram | vigente | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-024 | Cenário por Gemini grátis ou Haiku, à escolha | substituída por D-038 | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-025 | Cenário a cada 4 horas e botão que refaz tudo | vigente | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-026 | Calendário: Forex Factory com lista fixa de reserva | vigente | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-027 | Divisão de modelos e agentes | vigente | [processo](docs/decisoes/processo.md) |
| D-028 | Skills de design e teste no navegador em todo o projeto | vigente | [processo](docs/decisoes/processo.md) |
| D-029 | Propostas em imagem ou protótipo antes de mexer | vigente | [processo](docs/decisoes/processo.md) |
| D-030 | Ver funcionando antes de aprovar | vigente | [processo](docs/decisoes/processo.md) |
| D-031 | Um commit por fase; push só com autorização | vigente | [processo](docs/decisoes/processo.md) |
| D-032 | Simular dias com dados reais antes da Testnet | vigente | [processo](docs/decisoes/processo.md) |
| D-033 | Docker só na cópia do servidor | vigente | [processo](docs/decisoes/processo.md) |
| D-034 | Documentar para agentes e auditar antes do commit | vigente | [processo](docs/decisoes/processo.md) |
| D-035 | Queda no meio do início: o robô continua o início ao voltar | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-036 | Ordem antiga de outro banco: encerrar, avisar e liberar | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-037 | "Vender mesmo assim" não mexe na moeda parada | vigente | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| D-038 | Só Sem IA ou Gemini; Haiku removido por enquanto | vigente | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-039 | No celular, Básico/Avançado fica nos Ajustes | vigente | [interface](docs/decisoes/interface.md) |
| D-040 | Rodar na rede de casa só com senha; resumo de saúde no Telegram | vigente | [segurança e avisos](docs/decisoes/seguranca-e-avisos.md) |
| D-043 | Recompra pendente aparece no topo do Início, com o valor (D-041 e D-042 são da branch `login`) | vigente | [interface](docs/decisoes/interface.md) |

## Substituídas (não voltar)

Escolhas do usuário que mudaram:

| Antes | Agora |
|---|---|
| Haiku como segunda opção de IA (D-024) | D-038 |
| Número grande = "ganho sobre só segurar" (Fase 7) | D-016 |
| Espaçamento 5% do plano | D-008 |
| Experimento de 4 grades em paralelo (`compra_fixa_usdt`, 2026-12-11) | código apagado na 11.1; resultado no [histórico](HISTORY.md#simulação-no-servidor-12-10-a-12-14) |

Propostas do assistente que o usuário não adotou:

| Proposta | Vale |
|---|---|
| Toast crítico fica até fechar; comum some em 6 s; no máximo 3 | D-019 |
| Recusar segunda operação maior que o saldo do robô (recomendação da auditoria) | D-012 |

## Respostas convencionais (sem decisão)

| Data | Pergunta | Resposta |
|---|---|---|
| 12-09 a 12-22 | Aprovar fases 1 a 10 | aprovou (às vezes após "Quero ajustes" ou "Tenho ajustes") |
| 12-10 | Começar a Fase 5 com a simulação rodando em cópia | sim |
| 12-10 | Aprovar Fase 5 | "me ensine a fazer a simulação"; depois pergunta sobre Docker |
| 12-11 | Tamanho fixo das ordens no experimento das 4 grades | respondeu com o critério (D-011) |
| 12-14 | Aprovar Fase 6 | aplicar as decisões, depois aprovar |
| 12-15 | O que entra no Início (Básico e Avançado) | carteira, avisos, lucro, próximas ordens, distância aos stops; Avançado: estado do robô em janela, histórico, risco, curva; gráfico grande e coluna lateral (D-015; avisos depois saíram, D-018) |
| 12-15 | Estilo do cartão e secundárias | número grande e limpo (D-016) |
| 12-21 | Fonte de notícias de reserva | Cointelegraph Brasil (recomendada) |
| 12-21 | Resumo diário no Telegram | sim |
| 12-22 | Refazer o resumo de IA no botão | sim (D-025) |
| 12-22 | Enviar Fases 9 e 10 ao GitHub | sim (D-031) |
| 12-22 | Ajustes da Fase 11 | não escolheu; pediu auditoria |
