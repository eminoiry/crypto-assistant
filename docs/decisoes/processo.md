# Decisões: Processo

Índice: [DECISIONS.md](../../DECISIONS.md)

### D-027 · Divisão de modelos e agentes · vigente

- **Decisão:**
  - Sonnet: constrói o código e trata as informações dos documentos.
  - Opus: aconselha na arquitetura e antes de concluir; organiza os documentos; audita antes do commit (D-034). Dúvida de correção vai primeiro ao Opus; só o que ele não resolver vai ao usuário.
  - Subagente explorer: buscas no projeto e no histórico (Haiku se ele não conseguir).
- **O convencional seria:** Um modelo só.
- **Por quê:** motivo não dito
- **Onde:** conversa (processo)
- **Não fazer:** Não declarar pronto sem consultar o conselheiro.
- **Origem:** 2026-12-09, Fase 1; divisão dos documentos em 2026-12-22, Fase 11.1

### D-028 · Skills de design e teste no navegador em todo o projeto · vigente

- **Decisão:** apple-design, design-taste-frontend, web-design-guidelines, Hallmark; testes com playwright-cli.
- **O convencional seria:** Testar só com testes unitários.
- **Por quê:** "o design é algo muito importante, e os testes também"
- **Onde:** DESIGN.md; docs/skills.md
- **Não fazer:** Não mexer em tela sem seguir o DESIGN.md.
- **Origem:** 2026-12-09 e 15, Fases 2 e 8

### D-029 · Propostas em imagem ou protótipo antes de mexer · vigente

- **Decisão:** Cartão e disposição: opções em imagem para o usuário escolher antes de codar. Toast: protótipo antes do app.
- **O convencional seria:** Implementar direto.
- **Por quê:** "sem implementar nada ainda"
- **Onde:** processo
- **Não fazer:** Não refazer layout sem mostrar opções.
- **Origem:** 2026-12-15 e 22, Fases 8 e 9

### D-030 · Ver funcionando antes de aprovar · vigente

- **Decisão:** Antes de aprovar, o app é aberto no Chrome dele e navegado.
- **O convencional seria:** Aprovar pelo relatório.
- **Por quê:** "só para eu ver mesmo"
- **Onde:** processo
- **Não fazer:** Não enviar ao GitHub sem o sim dele.
- **Origem:** 2026-12-15, Fase 8

### D-031 · Um commit por fase; push só com autorização · vigente

- **Decisão:** Commits por fase. Push só quando ele disser.
- **O convencional seria:** Commits contínuos e push automático.
- **Por quê:** motivo não dito
- **Onde:** git log
- **Não fazer:** Não fazer push sem pedido explícito.
- **Origem:** 2026-12-14 e 22

### D-032 · Simular dias com dados reais antes da Testnet · vigente

- **Decisão:** Rodar por dias, com queda de rede e reinício, e não concluir por 41 dias de backtest. Na Testnet, usar WebSocket real.
- **O convencional seria:** Ir direto para a Testnet após os testes.
- **Por quê:** "não tratar o resultado de 41 dias como conclusão"
- **Onde:** scripts/relatorio_simulacao.py
- **Não fazer:** Não liberar modo real com base só em teste unitário.
- **Origem:** 2026-12-09, Fase 4. Rodada no servidor de 2026-12-10 a 14.

### D-033 · Docker só na cópia do servidor · vigente

- **Decisão:** A simulação roda numa cópia separada da pasta, em TV box Armbian, com Docker e scripts de ligar, parar, reiniciar e ver o log. O projeto principal fica sem Docker.
- **O convencional seria:** Docker no repositório.
- **Por quê:** "é só para o servidor, porque já rodo outras coisas via docker"
- **Onde:** fora do repositório
- **Não fazer:** Não adicionar Docker ao projeto principal.
- **Origem:** 2026-12-10, Fase 5

### D-034 · Documentar para agentes e auditar antes do commit · vigente

- **Decisão:** 3 etapas: corrigir tudo; DECISIONS.md e documentos para consulta de agentes (explorer, Sonnet, Opus); auditar com ponytail e Opus e, só se ele aprovar, commitar as Fases 11 e 11.1.
- **O convencional seria:** Commitar após os testes.
- **Por quê:** "buscando otimizar sempre para consultas posteriores de agentes de IA"
- **Onde:** AGENTS.md; DECISIONS.md; AUDITORIA.md
- **Não fazer:** Não commitar 11/11.1 sem a auditoria aprovar. Commit, não push.
- **Origem:** 2026-12-22, Fase 11.1
