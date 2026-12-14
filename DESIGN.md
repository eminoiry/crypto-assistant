# Design do app (vale para toda a interface, Fase 8 em diante)

Regras fixas. Cada tela nova é revisada contra elas e testada no navegador (Playwright) antes de ser entregue.

## Visual (estilo Apple, minimalista)
- Fonte do sistema (`system-ui`). Títulos grandes com espaçamento negativo (`-0.02em`) e linha apertada (1.05); corpo com linha 1.5 e espaçamento ~0. Tamanhos em `rem` (respeita o zoom do usuário).
- Cantos arredondados (cartões 20px, botões 14px), sombras suaves, muito espaço em branco. Tema claro/escuro (`prefers-color-scheme`, com chave manual).
- Barras e painéis translúcidos (`backdrop-filter`), sem divisores duros. Nunca uma camada translúcida clara sobre outra.
- **Destaque = quantidade de moeda** (ex.: "+0,0042 BTC"). USDT/BRL em tamanho secundário, rótulo "referência".
- Cores: uma cor de destaque só; verde/vermelho apenas para ganho/perda, sempre acompanhados de sinal (+/−) e texto, nunca só cor. Nada de violeta.
- Ação principal grande, sempre no mesmo lugar (parte inferior central). Ações destrutivas pedem confirmação clara.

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

Nota: partes da skill `design-taste-frontend` pensadas para sites de marketing (heróis, uma seção por tela, efeitos) não se aplicam a um painel de uso diário; vale dela só a disciplina de sistema único (um estilo de botão, de cartão, de raio) e de verificar em navegador real.
