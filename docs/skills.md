# Skills usadas

| Skill | Onde | Por quê | O que mudou | Limites |
|---|---|---|---|---|
| apple-design | desde a Fase 2; telas das Fases 7 a 9 | usuário pediu (D-028) | visual, materiais, molas, resposta ao toque, animações de botões e seletores | gestos físicos complexos não se aplicam a um painel |
| web-design-guidelines | Fases 2, 7, 8, 9 | idem | acessibilidade, foco, textos, números | - |
| design-taste-frontend | Fases 2 e 8 | idem | um só estilo de botão, cartão e raio; verificar no navegador | feita para sites de marketing: heróis, limite de palavras e efeitos não se aplicam (ver DESIGN.md) |
| hallmark | Fase 8 em diante | usuário chamou `/hallmark` e pediu para somar ao DESIGN.md | piso de regras de CSS, `sloplint --scope app`, sem maiúsculas espaçadas nem pontos de status | idem: partes de marketing não se aplicam |
| playwright-cli | Fases 2, 7, 8 | usuário pediu testes (D-028) | telas em vários tamanhos, claro e escuro | testes ao vivo depois passaram a usar o navegador (Chrome ou o do app) |
| anthropic-skills:chrome-browser | Fases 8 e 9 | o usuário queria ver o app (D-030) | demonstração e reprodução do bug dos toasts | - |
| claude-api | Fase 9 | parte de IA | chamadas ao Haiku e login `ant` | não vale para o Gemini |
| ponytail:ponytail | Fase 11.1 (auditoria e correções) | usuário pediu; também para a auditoria da Etapa 3 (D-034) | menor mudança completa; apagar código morto | - |
| ponytail:ponytail-audit | Fase 11.1 | faz parte do ponytail | achados classificados em AUDITORIA.md | só lê e testa |

Lint de CSS: `node <pasta do hallmark>/scripts/sloplint.mjs frontend/src/styles.css --scope app --genre modern-minimal`. Regras de design: [DESIGN.md](../DESIGN.md).
