# Design do app (vale para toda a interface, Fase 8 em diante)

Regras fixas. Cada tela nova é revisada contra elas e testada no navegador (Playwright) antes de ser entregue.

## Visual (estilo Apple, minimalista)
- Fonte do sistema (`system-ui`). Títulos grandes com espaçamento negativo (`-0.02em`) e linha apertada (1.05); corpo com linha 1.5 e espaçamento ~0. Tamanhos em `rem` (respeita o zoom do usuário).
- Cantos arredondados (cartões 20px, botões 14px), sombras suaves, muito espaço em branco. Tema claro/escuro (`prefers-color-scheme`, com chave manual).
- Barras e painéis translúcidos (`backdrop-filter`), sem divisores duros. Nunca uma camada translúcida clara sobre outra.
- **Destaque = quantidade de moeda** (ex.: "+0,0042 BTC"). USDT/BRL em tamanho secundário, rótulo "referência".
- Cores: uma cor de destaque só; verde/vermelho apenas para ganho/perda, sempre acompanhados de sinal (+/−) e texto, nunca só cor. Nada de violeta.
- Ação principal grande, sempre no mesmo lugar (parte inferior central). Ações destrutivas pedem confirmação clara.

## Estrutura da tela (revisada na Fase 8)
- **Menu lateral** (computador) que vira **barra de abas embaixo** (celular, abaixo de 60rem). Básico: Início, Carteira, Avisos, Ajustes. Avançado destrava Grade, Histórico e Cenário (entram com uma animação curta). A chave Básico/Avançado fica no pé do menu (no celular, é a chave "Modo avançado" em Ajustes, no cartão Aparência: D-039) e vale para o gráfico também.
- **Início** (computador): à esquerda o mercado e o que o robô faz (gráfico, próximas ordens, cenário do dia, curva do ganho); à direita o dinheiro (saldo total, proteção, risco em lista, carteira). As duas colunas terminam alinhadas. Sem operação, o cenário do dia fica à direita. Em coluna única: saldo, gráfico, proteção, ordens, cenário, risco, curva, carteira. Não há cartão de avisos: eles chegam por toast e ficam na página Avisos. Recompra limite esperando vira uma faixa no topo, com valor e cancelar (D-043).
- **Toasts de aviso** (`toasts.js`): computador no canto inferior direito, acima das ações; janela estreita ou toque, no topo. Comum sai em 10 s, crítico em 60 s, erro (sem dados de mercado, erro interno, comando que falhou) só quando fechado ou aberto. No máximo 5: o novo entra na ponta e empurra os outros; sai o mais antigo que não seja erro. O tempo pausa com o mouse em cima e com a aba escondida. Mouse: o cartão cresce e mostra o atalho e o X; toque: só a setinha, e tocar abre os Avisos. Arrastar para a direita remove. Movimento em mola, interrompível, só `transform`/`opacity`.
- **Cartão "Saldo total":** lucro dividido em "Lucro da grade" e "PnL flutuante" (e "Operações anteriores", se houver), que somam o lucro total. Decisão D-016 em [DECISIONS.md](DECISIONS.md).
- **Avançado soma:** página Histórico (execuções com hora, lado, preço, quantidade, valor e taxa), Risco e exposição, Curva do ganho (uma amostra por minuto), Grade e Cenário, e a janela de estado do robô ao clicar em "Robô ativo".
- Ação principal (Pausar/Retomar/Iniciar) e "Parar tudo" ficam sempre embaixo, no mesmo lugar, em todas as páginas.
- Ajustes é uma **página**, não um diálogo. Diálogos só para confirmar ação destrutiva e para iniciar operação.
- Estado vive no endereço (`#/rota?i=1h`): voltar, recarregar e favoritos funcionam. Tema, modo e intervalo ficam salvos.

## Gráfico (assinatura do app)
- Velas minimalistas em SVG próprio, sem biblioteca: grade fina com 3 a 5 linhas em preços redondos, rótulos de linha à esquerda por cima das velas, sem se sobrepor, preço à direita, etiqueta do último preço, dica com abertura/máxima/mínima/fechamento ao passar o ponteiro. Dados reais da Binance (via `/velas`); nunca inventados.
- **Básico:** só velas, 15 min, últimas 24 h. **Avançado:** intervalos 1m 5m 15m 1h 4h 1d; camadas opcionais Bollinger (20, 2), suportes e resistências (topos e fundos próximos do preço) e "Minha grade" (início, Stop-Loss, Stop-Gain e ordens). Indicadores calculados no backend com Decimal; a tela só desenha.
- Cor de vela alta/baixa usa os mesmos verde e vermelho de ganho/perda; o sinal sempre vai também em texto. Animações com propósito: última vela e camadas entram com fade curto, a etiqueta do preço desliza (`transform`), troca de página faz fade de 220 ms.

## Hallmark (piso obrigatório, escopo "tela de app")
Vale para todo CSS do app (conferido com `sloplint --scope app`, que deve voltar limpo):
- Toda cor passa por token em `:root` (usamos `light-dark()` para claro e escuro num bloco só). Nenhuma cor solta no resto do CSS.
- Nunca `transition: all`; nunca animar `width`/`height`/`top`/`left`. Só `transform` e `opacity`.
- `overflow-x: clip` em `html` e `body`. Foco visível instantâneo em todo controle.
- Rótulos, legendas e cabeçalhos de tabela em frase normal, sem MAIÚSCULAS espaçadas. Sem textos unidos por ponto médio, sem bolinhas decorativas de status (o estado do robô usa ícone e texto), sem cartão dentro de cartão com sombra, sem emoji como ícone, sem gradiente roxo.
- Primeira linha do CSS é o carimbo Hallmark, depois a linha de crítica.
- Cor de destaque só para ação principal, seleção e estado. Menu lateral só porque pedimos; regra do Hallmark é "ganhar o direito" com muitos destinos, então ele não cresce além dos atuais (4 no Básico, 7 no Avançado).
- Estados de carregando, vazio, erro e "robô inativo" em toda região que carrega dados.

## Movimento
- Feedback imediato ao pressionar (`:active`, 100 ms). Animar só `transform`/`opacity`.
- Molas sem bounce por padrão; sem animação travando a interface (tudo interrompível).
- `prefers-reduced-motion`: trocar movimento por fade curto. `prefers-reduced-transparency` e `prefers-contrast`: fundos sólidos.

## Regras de interface (web-design-guidelines)
- Todo controle com nome acessível, foco visível, alvo de toque ≥ 44 px, rótulos visíveis nos campos, erro junto do campo.
- Hierarquia de títulos sem pular nível, `lang="pt-BR"`, números tabulares nos valores, contraste de texto AA.
- Estados de carregando, vazio, erro e "robô inativo" desenhados em toda tela.

## Testes visuais e de uso (playwright-cli)
- Cada tela é aberta em 1440×900, 768×1024 e 390×844, nos temas claro e escuro, e com movimento reduzido.
- Checar: sem rolagem lateral, sem texto cortado, fluxo principal clicável por teclado, console sem erros, capturas salvas em `shots/`.
- Fluxos mínimos: iniciar operação em simulação, escolher estratégia, aprovar/recusar aviso, botão de emergência.

Nota: partes da skill `design-taste-frontend` e do Hallmark pensadas para sites de marketing (heróis, uma seção por tela, limite de palavras, efeitos) não se aplicam; vale a disciplina de sistema único (um estilo de botão, de cartão, de raio), a verificação em navegador real e o piso acima.

## Reações e movimento

- Todo controle responde ao pressionar (`scale` 0.97); o hover só existe em `(hover: hover)`. Botão desativado não reage.
- Controles segmentados têm um só indicador deslizante (até 6 opções).
- Diálogo e painel do robô entram e saem pelo mesmo caminho e podem ser interrompidos. Com "reduzir movimento", só opacidade.
- Avisos: "Marcar todos como lidos" no cabeçalho, só quando há não lidos; marca até o último aviso mostrado.
- **Cenário**: computador, à esquerda o resumo e "Se acontecer", à direita a estratégia (primeiro) e a agenda; embaixo, em largura total, Bitcoin e Ethereum (veredito à esquerda, janelas à direita) e depois notícias e economia. Celular: estratégia, resumo, se acontecer, agenda, Bitcoin e Ethereum, notícias. A primeira frase do resumo é a manchete. Sem cartão dentro de cartão.
- **Histórico** em tela estreita: cada execução vira um bloco com rótulo e valor; nunca rolagem lateral.
- **Testnet**: pílula "Testnet" (fundo de aviso) ao lado do estado do robô, em todas as telas; os textos de "simulação" passam a dizer Testnet.
