# Guia para agentes

Robô de grid trading BTC/USDT para uma pessoa só. Python (FastAPI, SQLite) e React, num processo local. Opera em simulação (`paper`) ou na Binance Testnet. **Não há modo real.** O objetivo é aumentar a quantidade de **BTC**, não de dólar.

A Fase 12 (modo real) não foi autorizada. Estado de cada fase: [HISTORY.md](HISTORY.md).

Leia só o que a tarefa pede, pelo índice abaixo. Fale com o usuário em português simples.

## Regras que nunca se quebram

Dinheiro e robô:

1. Não criar caminho para a Binance real nem liberar modo real sem autorização explícita do usuário.
2. O robô não vende nem compra a mercado por conta própria. Única exceção: vender o lucro no Stop-Gain, com "Converter lucro" ligado, dentro da regra (D-006) e **sem estar pausado**.
3. Pausado: os stops continuam vigiando, mas nada é vendido nem comprado (D-007).
4. Pedido sem resposta da corretora nunca é repetido sem conferir antes.
5. Botão no Telegram só pode reduzir risco (D-022).
6. Quantia, preço e taxa: `Decimal`, nunca float. A tela não calcula dinheiro.
7. Antes de mexer no motor, na corretora, na API ou no banco, leia os [invariantes](ARCHITECTURE.md#invariantes-nunca-quebrar).

Trabalho:

8. Não ler, mostrar nem editar o `.env`. Nenhum segredo, e-mail ou saldo em código, log, documento ou conversa.
9. Commit só quando o usuário pedir, um por fase; push só com autorização própria (D-031). As Fases 11 e 11.1 só entram depois de a auditoria final aprovar (D-034).
10. Não contrariar uma decisão de [DECISIONS.md](DECISIONS.md) sem perguntar. Se o motivo é "motivo não dito", não invente um.
11. Mudança de layout: mostrar opções em imagem ou protótipo antes de codar (D-029) e seguir o [DESIGN.md](DESIGN.md).

## Comandos

```bash
.venv/bin/python -m pytest -q        # testes: rápidos, sem Testnet
cd frontend && npm run build         # monta a tela em frontend/dist
```

- Testes da tela, modo dev e instalação: [rodar e testar](docs/arquitetura/api-e-tela.md#rodar-e-testar).
- `scripts/rodar_robo.py` liga o robô **de verdade**, conforme o `.env`. Não rode sem o usuário pedir.

## Armadilhas

- **Nunca importe nem execute `scripts/testar_*.py` para "ver se funciona".** Eles não têm `__main__`: só o import já cria ordens na Testnet (`testar_testnet.py`) ou manda mensagem no Telegram (`testar_telegram.py`). Já aconteceu. Para checar sintaxe: `.venv/bin/python -m py_compile <arquivo>`. Efeito de cada script: [tabela](ARCHITECTURE.md#scripts-cuidado-alguns-agem-de-verdade).
- **O `.env` pode estar com `TRADING_MODE=testnet`.** Tudo o que chama `carregar` de `backend/config.py` passa a usar a Testnet e o banco `-testnet`. Os testes não: `tests/conftest.py` força `paper`.
- `scripts/relatorio_simulacao.py` só entende banco de simulação: na dúvida, passe `--db`.
- `Robo.atomico` volta ao último commit, não ao início do bloco: não chame `_gravar` no meio de uma conta ([motor](docs/arquitetura/motor.md#atomicidade-e-recarga)).
- O Stop-Loss só existe com o robô ligado; não é ordem na Binance.
- Preço da Testnet salta e a taxa lá é 0%: resultado nela não mede a estratégia.
- Rota nova na API: incluir o prefixo em `frontend/vite.config.js`.
- `RESULTADOS_BACKTEST.md` é gerado por script: não edite à mão.
- Datas da conversa estão em UTC; as do git, em -03.

## Onde está cada coisa

| Pergunta | Arquivo |
|---|---|
| O que o usuário decidiu? Posso mudar isto? | [DECISIONS.md](DECISIONS.md) (tabela D-001 a D-043) |
| Decisões de dinheiro, grade, stops, pausa, aporte | [dinheiro-e-estrategias](docs/decisoes/dinheiro-e-estrategias.md) |
| Decisões de tela, gráfico, toasts | [interface](docs/decisoes/interface.md) |
| Decisões de Telegram, IA, notícias, calendário | [seguranca-e-avisos](docs/decisoes/seguranca-e-avisos.md) |
| Decisões de modelos, commits, simulação, Docker | [processo](docs/decisoes/processo.md) |
| Que módulo faz o quê? Tabelas do banco? Invariantes? | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Como funcionam grade, stops, pausa, comandos, lucro? | [motor](docs/arquitetura/motor.md) |
| Como funcionam ordens, Testnet, pedido sem resposta? | [corretoras](docs/arquitetura/corretoras.md) |
| Rotas, telas, avisos, Telegram, cenário por IA? | [api-e-tela](docs/arquitetura/api-e-tela.md) |
| Regras visuais, movimento, acessibilidade? | [DESIGN.md](DESIGN.md) |
| O que houve em cada fase? Que lições ficaram? | [HISTORY.md](HISTORY.md) |
| Que erros a auditoria achou? Quantos testes passam? | [AUDITORIA.md](AUDITORIA.md) |
| Que skills foram usadas, onde e por quê? | [skills](docs/skills.md) |
| Como a grade foi em alta, queda e lateral? | [RESULTADOS_BACKTEST.md](RESULTADOS_BACKTEST.md) (grade de 1% em velas de 1 h; todas param em poucos dias: ver a coluna "Terminou") |
| Como instalar, ligar o Telegram, usar a Testnet? | [README.md](README.md) |
| Qual era o plano original e o que falta na Fase 12? | [PLANO_PILOTO](PLANO_PILOTO_ASSISTENTE_TRADING.md) (onde divergir, vale DECISIONS.md) |

## Qual modelo faz o quê (D-027, D-034)

| Papel | Quem |
|---|---|
| Buscar no projeto e no histórico | subagente explorer; Haiku se ele não conseguir |
| Construir código; tratar as informações dos documentos | Sonnet |
| Aconselhar na arquitetura e antes de dar por concluído | Opus |
| Organizar documentos; auditar com ponytail antes do commit | Opus |
| Dúvida durante uma correção | Opus primeiro; só o que ele não resolver vai ao usuário |

## Ao terminar uma mudança

1. Rode os testes; se mexeu na tela, faça o build e confira no navegador (tamanhos e temas em [DESIGN.md](DESIGN.md)).
2. Atualize o documento dono do fato. Um fato mora em um só arquivo; os outros apontam para ele.
3. Decisão nova do usuário: linha em DECISIONS.md e bloco em `docs/decisoes/`, com o motivo nas palavras dele ou "motivo não dito".
4. Diga o que não foi testado.
