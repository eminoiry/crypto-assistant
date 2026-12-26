# Histórico

Datas da conversa, em UTC. As Fases 1 a 6 foram commitadas de uma vez, depois de feitas: um commit antigo isolado pode não passar nos testes. Decisões: [DECISIONS.md](DECISIONS.md).

| Fase | Commit | Entregue | O usuário mudou | Bugs e lições |
|---|---|---|---|---|
| 1 Base (12-09) | `36c17dc` | estrutura, SQLite, config, `/health` | taxa na moeda (D-001) | - |
| 2 Exchange (12-09) | `058bdf3` | interface de corretora, PaperExchange, DESIGN.md | pediu skills de design e testes (D-028) | dependências sem versão: fixadas |
| 3 Velas (12-09) | `344d8f7` | WebSocket, histórico, indicadores | terminar o que não dependia de fase futura | macOS: usar `certifi`; erro de callback não pode derrubar o feed |
| 4 Motor (12-09) | `a28749a` | grade, Conservador, backtest em vários períodos | D-002 a D-005, D-032 | backtest de 41 dias não é conclusão |
| 5 Agressivo e avisos (12-10) | `e1d06df` | Agressivo, comandos, app, Telegram, API | D-006, D-007, D-022, D-023 | "database is locked" após queda de rede; Telegram mostrava UTC em vez de -3 |
| 6 SPQVJ (12-14) | `8a83276` | SPQVJ, simulação ao vivo, experimento de grades | D-008 a D-010; pediu para revisar o que foi feito antes da 7 | SPQVJ a 1% desarma em ~1 dia numa queda |
| 7 Carteira (12-15) | `1a0f228` | painel (backend), ganho em moeda, USDT/BRL | número grande (depois trocado, D-016) | API quebrava com acesso ao banco em threads; tela ficava branca com dado inesperado |
| 8 Interface (12-15) | `8105a48` a `834f457` | React/Vite, Básico/Avançado, gráfico, histórico, risco | várias rodadas: D-013 a D-017 | ordens a mercado fora do histórico; bancos antigos sem marcador de início contam todas as execuções no lucro da grade |
| 9 Notícias e cenário (12-21/22) | `e16553c` | notícias, resumo por IA, calendário, toasts, revisão da tela | D-018 a D-021, D-024 a D-026 | toasts: avisos saídos ocupavam lugar; IA sugeriu "compras pontuais" (conferir textos de vez em quando) |
| 10 Correlação (12-22) | `7940261` | BTC x ETH no cenário; Stop-Gain do Agressivo só se o ETH confirmar (corr. ≥ 0,6 em 30 d) | regra escolhida pelo assistente e aprovada com a fase | operar ETH e "Adicionar moeda" ficaram fora do plano |
| 11 Testnet (12-22) | ff137ed | BinanceExchange, `scripts/testar_testnet.py` | ajustes; pediu auditoria | compra e venda no mesmo intervalo paravam o robô; sugestão pedia mais USDT que a conta; ordens executadas ficavam "abertas"; salto de preço da Testnet disparou Stop-Loss |
| 11.1 Auditoria (12-22) | ff137ed | ver abaixo | aporte (D-012), D-034 | ver abaixo |

## Simulação no servidor (12-10 a 12-14)
TV box Armbian, Docker numa cópia (D-033). Sobreviveu a quedas de rede e reinício. 4 grades por ~92 h: 0,5% teve mais ganho e mais taxa; 1% fez 81% do ganho com 27% das taxas; 5% não executou. Mercado lateral, um período só: não é conclusão.

## Fase 11.1 (auditoria e correções)
Detalhe: [AUDITORIA.md](AUDITORIA.md). 3 críticos, 10 importantes, 9 menores, todos corrigidos; depois, mais uma rodada de achados. Contagem de testes: só lá.

Depois do primeiro commit (12-22), a pedido do usuário: queda no meio do início, ordem de outro banco e moeda parada no "Vender mesmo assim" (D-035 a D-037); Haiku removido (D-038); chave Básico/Avançado no celular (D-039); e testes ao vivo na Testnet, no Gemini, no Telegram e na tela (movimento reduzido e teclado).

### Lições
- Os testes não pegaram os críticos porque a Binance falsa tinha saldo fixo e nunca iniciava uma segunda operação de outro tamanho.
- Não importar os [scripts](ARCHITECTURE.md#scripts-cuidado-alguns-agem-de-verdade) para checar erros (aconteceu: uma compra na Testnet e uma mensagem de TESTE no Telegram).
- Compra a mercado pode demorar mais que 2,5 s na Testnet (causa provável de uma falha do script); o limite para ordem a mercado é 5 s.
- Em etapas com skill de design, medir no navegador real; os testes não pegam sobreposição nem quebra de linha.

## Ainda não provado
De 23 a 26/12 o robô rodou 3 dias na Testnet (reinício e queda de internet inclusos) e as dependências foram conferidas. Falta provar: leitor de tela, taxa real, reinício mensal da Testnet de verdade, ordem executando com o robô ligado e sem internet, modo real (não existe; Fase 12 não autorizada).
