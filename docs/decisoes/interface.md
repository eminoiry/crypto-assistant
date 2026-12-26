# Decisões: Interface

Índice: [DECISIONS.md](../../DECISIONS.md)

### D-013 · Gráfico de velas obrigatório; indicadores só no Avançado · vigente

- **Decisão:** Básico: velas minimalistas, sem indicadores. Avançado: tempos (1m a 1d), Bollinger, suportes e resistências; a grade do robô foi acréscimo do assistente.
- **O convencional seria:** Painel sem gráfico, ou indicadores para todos.
- **Por quê:** "ter o gráfico para o usuário sentir que está em uma plataforma séria de trading"; indicadores "para dar a impressão de que entrou em modo avançado"
- **Onde:** frontend/src/Grafico.jsx `Grafico`
- **Não fazer:** Não pôr indicadores no Básico.
- **Origem:** 2026-12-15, Fase 8

### D-014 · Poucos itens no Básico, mais no Avançado; animação com propósito · vigente

- **Decisão:** Menu lateral curto no Básico; o Avançado desbloqueia mais. Cada item precisa justificar o lugar. Animações sempre com propósito.
- **O convencional seria:** Uma tela única com tudo.
- **Por quê:** motivo não dito
- **Onde:** frontend/src/App.jsx `BASICO`, `AVANCADO`; DESIGN.md
- **Não fazer:** Não adicionar item de menu sem necessidade.
- **Origem:** 2026-12-15, Fase 8

### D-015 · Início denso e sem buracos · vigente

- **Decisão:** O usuário gosta do volume de informação (mas nada de vazio). Em telas largas, duas colunas; em uma coluna, o resultado vem antes do gráfico.
- **O convencional seria:** Tela minimalista.
- **Por quê:** "agora ficou simples demais"; buracos vazios "isso não está certo"
- **Onde:** App.jsx (classes `o1`..`o9`); frontend/src/styles.css
- **Não fazer:** Não enxugar a tela por conta própria. Não deixar espaço vazio.
- **Origem:** 2026-12-15, Fase 8

### D-016 · Cartão "Saldo total" no padrão exchange · vigente

- **Decisão:** Número grande: BTC total da carteira (inclui BTC fora do robô). Abaixo, lucro total do robô. Depois "Lucro da grade" (realizado) e "PnL flutuante" (aberto), Disponível, Em ordens, estimativas em USDT e R$. Sem "contra só segurar".
- **O convencional seria:** Mostrar o patrimônio do robô (recomendado) ou o "ganho sobre só segurar" como principal.
- **Por quê:** "essas palavras não estão nada profissionais"; o motivo do BTC total não foi dito
- **Onde:** frontend/src/Paginas.jsx `Resumo`; portfolio/painel.py `lucro_da_grade`
- **Não fazer:** Não usar rótulos como "Tinha no início". Não voltar "contra só segurar".
- **Origem:** 2026-12-15, Fase 8 (substitui o número grande "ganho sobre só segurar", escolhido na Fase 7)

### D-017 · "Parar tudo" translúcido com contorno vermelho · vigente

- **Decisão:** Fundo 50% translúcido, contorno vermelho; 80% no mouse; reage ao clique.
- **O convencional seria:** Botão de perigo sólido ou transparente.
- **Por quê:** "não pode ser transparente senão fica ruim a leitura"
- **Onde:** styles.css `.btn.perigo`
- **Não fazer:** Não deixar 100% transparente.
- **Origem:** 2026-12-15, Fase 8

### D-018 · Cenário do dia nos dois modos; sem cartão "Últimos avisos" · vigente

- **Decisão:** O cartão de avisos sai (já há o botão lateral). Avisos viram toasts.
- **O convencional seria:** Manter um cartão de últimos avisos.
- **Por quê:** "já há um botão fácil de avisos na esquerda"
- **Onde:** App.jsx (`ResumoCenario`); frontend/src/toasts.js
- **Não fazer:** Não recriar o cartão.
- **Origem:** 2026-12-22, Fase 9

### D-019 · Regras dos toasts · vigente

- **Decisão:** Erro fica até fechar ou abrir; crítico sai em 60 s; comum em 10 s. Até 5 na tela. O aviso novo entra embaixo e empurra a pilha, inclusive críticos. Mouse expande e mostra seta e X; no celular só a seta, e arrastar remove (só para a direita: escolha do assistente). Medidas em [DESIGN.md](../../DESIGN.md).
- **O convencional seria:** Todos somem sozinhos, ou crítico fica até fechar (proposta do assistente).
- **Por quê:** 5: "gostei de estar exibindo 5"; demais: motivo não dito
- **Onde:** toasts.js `MAX`, `TEMPO`
- **Não fazer:** Não dar tempo ao erro. Não deixar toasts se cruzarem.
- **Origem:** 2026-12-22, Fase 9 (a resposta "Crítico fica parado" foi engano, corrigido pelo próprio usuário em seguida)

### D-020 · Cenário: estratégia primeiro · vigente

- **Decisão:** No celular "Estratégia que combina" vem primeiro; no desktop, acima dos eventos.
- **O convencional seria:** Notícias ou resumo primeiro.
- **Por quê:** "a disposição das informações não está clara"
- **Onde:** frontend/src/Paginas.jsx `Cenario`; styles.css
- **Não fazer:** Não reordenar sem pedir.
- **Origem:** 2026-12-22, Fase 9

### D-021 · Vela mostra data e fuso · vigente

- **Decisão:** O balão da vela mostra data, hora e código do fuso (o do computador: escolha do assistente).
- **O convencional seria:** Só a hora.
- **Por quê:** motivo não dito
- **Onde:** frontend/src/format.js `dataHoraFuso`
- **Não fazer:** Não mostrar horário sem fuso (houve reclamação de hora em UTC no Telegram).
- **Origem:** 2026-12-22, Fase 9

### D-039 · No celular, Básico/Avançado fica nos Ajustes · vigente

- **Decisão:** Em tela estreita (abaixo de 60rem) aparece a chave liga/desliga "Modo avançado" em Ajustes, no cartão Aparência, com uma linha dizendo o que ela mostra. No computador continua no pé do menu.
- **O convencional seria:** A chave junto do menu ou no topo.
- **Por quê:** motivo não dito
- **Onde:** frontend/src/Config.jsx; styles.css `.so-estreito`
- **Não fazer:** Não pôr a chave na barra de abas.
- **Origem:** 2026-12-22, depois da Fase 11.1

## D-043 — Recompra pendente no topo do Início · vigente

- **Decisão:** enquanto há recompra limite esperando, uma faixa no topo do Início (nos modos Básico e Avançado) e na Grade mostra o valor da ordem, a quantidade, o preço e o botão "Cancelar recompra".
- **O convencional seria:** deixar só na página Grade, como era.
- **Por quê:** motivo não dito (escolha da opção A entre três protótipos, pedindo "exiba qual o valor dessa ordem dentro do campo").
- **Onde:** frontend/src/Paginas.jsx `Recompra`; backend/api/leitura.py `_recompra`
- **Não fazer:** calcular o valor na tela.
- **Origem:** 2026-12-26, CRYP-37
