# Decisões: Segurança, avisos e dados externos

Índice: [DECISIONS.md](../../DECISIONS.md)

### D-022 · Telegram só avisa, com um botão: "Pausar robô" · vigente

- **Decisão:** Aprovações só no app. O botão tem confirmação e só funciona no chat autorizado. Faz a mesma pausa do app (D-007): cancela as ordens abertas e não cria novas, sem vender nem comprar.
- **O convencional seria:** Aprovar ações (ex.: subir stop) pelo Telegram.
- **Por quê:** "Botões no Telegram só podem reduzir risco, nunca aumentar."
- **Onde:** backend/notifications/telegram.py
- **Não fazer:** Não criar botão que venda, compre ou aumente risco.
- **Origem:** 2026-12-10, Fase 5 (gatilho D)

### D-023 · Aviso de alta forte durante a operação, sempre no Telegram · vigente

- **Decisão:** Dispara durante a operação (não só no Stop-Gain) e vai ao Telegram mesmo fora dos níveis escolhidos.
- **O convencional seria:** Avisar só no fim.
- **Por quê:** motivo não dito
- **Onde:** central.py `SEMPRE_TELEGRAM`; grid_base.py `_avisar_alta_forte`
- **Não fazer:** Não filtrar `alta_forte` por nível.
- **Origem:** 2026-12-09/10, Fases 4 e 5

### D-024 · Cenário por Gemini grátis ou Haiku, à escolha · substituída por D-038

- **Decisão:** Escolha em Ajustes. O padrão do app é sem IA (só regras).
- **O convencional seria:** Um só provedor (o recomendado era o Sonnet, pago).
- **Por quê:** motivo não dito (o usuário escreveu a própria opção)
- **Onde:** backend/analysis/ia.py `gemini`; backend/analysis/cenario.py
- **Não fazer:** Não enviar saldo nem operação à IA: vão só manchetes, números de mercado e agenda (no plano grátis, o Google usa o que recebe).
- **Origem:** 2026-12-21, Fase 9

### D-038 · Só Sem IA ou Gemini · vigente

- **Decisão:** A escolha em Ajustes tem só "Sem IA" (padrão) e "Gemini". O Haiku saiu.
- **O convencional seria:** Manter um segundo provedor.
- **Por quê:** "por enquanto pode remover (...) já está funcionando muito bem assim"
- **Onde:** backend/analysis/ia.py, cenario.py `provedor_escolhido`; frontend/src/Config.jsx
- **Não fazer:** Não trazer o Haiku de volta sem pedido. Não enviar saldo nem operação à IA.
- **Origem:** 2026-12-22, depois da Fase 11.1

### D-025 · Cenário a cada 4 horas e botão que refaz tudo · vigente

- **Decisão:** Gera a cada 4 h. "Atualizar notícias e resumo" refaz o relatório e gasta uma chamada da chave de IA.
- **O convencional seria:** 1 por dia mais botão (recomendado).
- **Por quê:** motivo não dito
- **Onde:** cenario.py `INTERVALO_MS`; api/main.py `/cenario/atualizar`
- **Não fazer:** Não aumentar a frequência sem avisar o custo.
- **Origem:** 2026-12-21/22, Fase 9

### D-026 · Calendário: Forex Factory com lista fixa de reserva · vigente

- **Decisão:** JSON semanal gratuito, só USD de alto impacto, cache, lista fixa do FOMC se falhar, eventos das próximas 48 h no prompt, horário de Brasília. A IA explica cada evento em uma linha em português, com o nome original embaixo.
- **O convencional seria:** API oficial paga ou RSS.
- **Por quê:** "Não precisamos de RSS nem de APIs pagas"; cache "para evitar bloqueios"
- **Onde:** backend/news/calendario.py; backend/news/calendario_fixo.json
- **Não fazer:** Fonte não oficial: não depender dela sem a reserva. Lista fixa só tem o Fed; atualizar uma vez por ano. O pedido falava em faireconomy.media; o endereço real é nfs.faireconomy.media.
- **Origem:** 2026-12-22, Fase 9

## D-040 — Servidor de casa com senha e resumo de saúde · vigente

- **Decisão:** com `APP_SENHA` no `.env` e `--host 0.0.0.0`, a tela abre por `ip:porta` na rede de casa e pede a senha em tudo. Sem senha continua só na própria máquina. `SAUDE_HORAS` manda no Telegram um resumo (ligado há quanto, preço chegando, estado, ordens, Binance, avisos críticos), sem saldos. No servidor: a cada 1 hora.
- **O convencional seria:** túnel SSH ou HTTPS com login de verdade.
- **Por quê:** "esse notebook eu uso para outras coisas"; "poder acessar via ip-do-servidor:porta e assim monitorar o funcionamento"; "notificações periódicas de saúde do sistema"
- **Onde:** backend/api/main.py; scripts/rodar_robo.py; backend/engine/servico.py `resumo_saude`
- **Não fazer:** expor na internet (senha vai sem criptografia e sem limite de tentativas); liberar `--host` sem senha.
- **Origem:** 2026-12-23
