# Fase 11.1: Auditoria (22/12/2026)

Feita com o Opus e a skill de auditoria do ponytail, só lendo e testando (nada foi alterado). Base: 202 testes passando.
"Reproduzido" = o erro aconteceu num teste com a Binance falsa ou em simulação. Nada disto foi provocado na Testnet real.
**Confirmei de novo** os itens 1, 2, 3 e 4.

## Situação depois das correções (22/12/2026)

**Os 22 itens foram corrigidos** (a reauditoria achou 2, 3, 9 e 14 ainda abertos em parte; ver abaixo). 343 testes passando (testes novos em `tests/test_auditoria.py`, incluindo varreduras que interrompem o robô nos pontos de gravação da grade e em cada chamada à Binance falsa, antes e depois do efeito).

- Item 3: por decisão do usuário, pedir mais do que o robô tem vira **aporte** (sai da conta, conta como capital, a tela avisa antes). "Vender" não mexe na moeda que sobrou de operações anteriores.
- Itens 1 e 2: qualquer interrupção volta ao último estado salvo; ordem a mercado é anotada antes de enviar; "Vender" nunca é repetido sozinho.
- Testado na Testnet depois das correções: encerramento (SIGTERM) e `kill -9` com ordens abertas, Stop-Loss com venda, nova operação com aporte. Conta e robô bateram em zero.
- Apagado: opções mortas, funções sem uso, experimento das 4 grades, `runner.py`, `simular_ao_vivo.py`, `package.json` vazio.
- Os itens abaixo ficam como registro do que foi achado.

### Achados posteriores (corrigidos)

| O que acontecia | Agora |
|---|---|
| Com o robô pausado, o Stop-Gain podia vender o lucro. | Encerra sem vender. Se "Converter lucro" estava ligado e há lucro que alcance a quantidade mínima, oferece "Vender mesmo assim". |
| Uma queda durante a venda do Stop-Gain podia deixar a operação encerrada sem aviso. | O aviso `stop_gain` é gravado antes da venda. |
| Proposta de subir o Stop-Gain seguia pendente depois de a operação parar. | Expira no Stop-Loss, no Stop-Gain e em "Parar tudo". |
| "Parar tudo" dizia que cancelou a recompra limite sem confirmação. | Só diz se a corretora confirmar; a linha em `orders` vira `CANCELADA`. |
| A tela ignorava `TELEGRAM_NIVEIS` ao mostrar os níveis. | `leitura.estado` usa esse padrão. |
| `relatorio_simulacao.py` não lia o banco da configuração. | Padrão `data/assistente.db`, o da simulação (ou `--db`). |
| "Vender mesmo assim" depois da pausa oferecia o maior dos dois lucros. | Com os dois positivos, vende o menor. |
| Reinício da Testnet sem ordem aberta não pausava nem avisava. | Pausa e avisa ao ligar. |

### Reauditoria (Opus, 22/12/2026): reprovada, depois corrigida

Todos reproduzidos com a Binance falsa. Testes que continuam a operação depois de cada falha foram somados.

| O que acontecia | Agora |
|---|---|
| "Vender mesmo assim" vendia duas vezes se a resposta se perdesse. | A oferta sai antes do envio. |
| Venda sem resposta que já tinha executado era recriada. | A ordem redescoberta volta ao degrau. |
| Cancelamento parcial com negócio atrasado vendia demais. | Só cancela com os negócios lidos; não inicia outra grade com ordem sem desfecho. |
| SPQVJ e "Reiniciar" punham a moeda parada na grade. | A moeda parada fica fora. |
| Ordem a mercado atrasada podia duplicar. | "Não existe" só vale após o prazo. |
| Recompra limite e a mercado somavam. | A segunda é recusada. |
| Execução recuperada sumia do histórico. | Registrada ao processar. |
| Início gravado sem a marca de tempo; consultas lentas no laço; aviso errado no Stop-Gain sem resposta. | Corrigidos. |

### Segunda reauditoria: reprovada em um ponto, depois corrigida

| O que acontecia | Agora |
|---|---|
| A limpeza de órfãs dava a ordem por cancelada sem os negócios do que já tinha executado. | Espera os negócios, também se a ordem não estiver registrada. |
| Recompra limite cancelada pela Binance continuava na tela. | Sai da tela. |
| O Stop-Gain automático podia vender a moeda parada. | Vende no máximo a moeda da operação. |

Veredito final da reauditoria (Opus, 22/12/2026): **aprovado**.

### Decididos depois do veredito (D-035 a D-037)

| O que acontecia | Agora |
|---|---|
| Início interrompido desfazia a operação, mas a execução entrava na conta (saldo podia ficar negativo). | A operação é salva antes de enviar as ordens e o início continua. |
| Ordem antiga de outro banco travava o robô sem aviso. | Encerrada com aviso. |
| "Reiniciar" limitado pelo USDT marcava como parada a moeda da própria operação, e "Vender" não a vendia. | Só o "Iniciar operação" define o que fica parado. |
| Na tela de início, a sugestão atrasada apagava o USDT digitado. | O valor digitado fica. |
| "Vender mesmo assim" podia completar a venda com moeda parada. | Vende no máximo a moeda da operação (D-037). |

### Abertos

| Achado | Prazo |
|---|---|
| Erro interno no meio do início responde "falhou", mas a operação fica salva e continua: a mensagem confunde. | Só mensagem |
| Ordem antiga com negócios antes e depois do banco atual, executada na hora do cancelamento, pode continuar bloqueando. Nada é movido. | Janela mínima |
| Ordem parcial cancelada na limpeza de órfãs pode ficar "ABERTA" no histórico; venda a mercado recuperada aparece como "grade". | Só visual |

Funcionamento: [motor](docs/arquitetura/motor.md#stop-loss-e-stop-gain). Testes: fim de `tests/test_auditoria.py` (o padrão do Telegram e o banco do relatório não têm teste próprio).

### Testes finais (22/12/2026, depois de D-035 e D-036)

- **Testnet:** `kill -9` no meio do início, depois de 1 a 6 ordens na corretora. Conta, banco e execuções bateram (diferença zero). Quando uma ordem executou com o robô fora, ele religou pausado; "Retomar" completou a grade (6 de 6).
- **Binance Testnet:** `myTrades` com `orderId` devolve só os negócios daquela ordem, como o D-036 precisa. O caso inteiro "ordem antiga de outro banco" não foi provocado ao vivo.
- **Tela:** início com aporte, cancelar recompra, Carteira, Ajustes, Avisos, Histórico e Cenário a ~1024 px no tema escuro; Stop-Gain e "Vender mesmo assim" também no celular claro; Stop-Loss e "Reiniciar" no tablet claro. 1440×900 não foi conferido.
- **IA:** o Gemini respondeu ao vivo.
- **Telegram:** o aviso de teste chegou e o botão "Pausar robô" pausou o robô simulado (0 ordens abertas).
- **Tela, segunda rodada:** 7 telas em 1440×900, 768×1024 e 390×844, claro e escuro, com movimento reduzido: sem rolagem lateral, texto cortado, animação longa ou erro no console. Só com teclado: iniciar, pausar, retomar, parar tudo e Esc, com foco visível.
- **Corrigido nesta rodada:** o foco se perdia ao iniciar ou parar a operação; seletores e chaves tinham área de toque abaixo de 44 px.
- **Haiku:** removido (D-038).
- **Depois:** a chave Básico/Avançado passou a existir no celular (D-039) e a Grade sem ordens agora diz que está vazia; conferidos em 390, 768 e 1440 px.
- **Não testado:** vários dias ligado; leitor de tela.

## Críticos
| # | O que acontece | Onde | Correção |
|---|---|---|---|
| 1 | Se o programa é encerrado, ou o banco trava, enquanto conta execuções, elas se perdem. O robô segue com saldo errado, sem pausar nem avisar. | `grid_base.py` `processar`, `robo.py` `aplicar`, `rodar_robo.py` | Em qualquer erro, recarregar o último estado salvo e nunca salvar pela metade; tratar o encerramento (SIGTERM) dentro do laço. |
| 2 | "Vender" pode vender duas vezes: se a gravação falha depois de a Binance vender, o robô diz "falhou" e aceita outro clique. | `grid_base.py` `_mercado`, `comandos.py` | Mesma correção do 1; recusar comandos até a primeira conferência com a Binance. |
| 3 | Uma segunda operação não confere o que o robô já tem. Maior: ficou com **-0,24 BTC** (vendeu fora da carteira dele). Menor: "Vender" liquidou a carteira antiga inteira. Vale também na simulação. | `robo.py` `iniciar`, `grid_base.py` | Recusar quantidade ou USDT acima do que o robô tem. Somar ou retirar capital é decisão sua. |

## Importantes
| # | O que acontece | Onde | Correção |
|---|---|---|---|
| 4 | Um site malicioso aberto no navegador pode comandar o robô (DNS rebinding). Testado no servidor, não num navegador. | `api/main.py` | Aceitar só os endereços `127.0.0.1` e `localhost`. Não esperar a Fase 12. |
| 5 | Erro do Telegram ou do banco derruba o robô inteiro; o Stop-Loss para de vigiar. | `engine/servico.py` | Proteger a tarefa do Telegram e o registro de erro. |
| 6 | Quantidade pequena demais inicia uma operação que nunca negocia. | `grid_base.py` `iniciar` | Conferir quantidade e valor mínimos. |
| 7 | Execução parcial minúscula seguida de pausa elimina um degrau da grade. | `grid_base.py` `recolher` | Manter o restante como pendente. |
| 8 | Reinício mensal da Testnet passa despercebido se não havia ordem aberta; o robô deixa de contar execuções. | `exchange/binance.py` | Conferir o reinício ao ligar. |
| 9 | "Recomprar mais barato" pode criar duas compras ou deixar uma sem controle. | `grid_base.py` | Recusar a segunda; cancelar antes de nova operação. |
| 10 | Binance lenta congela tudo, inclusive "Parar tudo" e a tela (até cerca de 1 minuto). O README afirma o contrário. | `exchange/binance.py` | Limite de 2 a 3 s para criar e cancelar; corrigir o README. |
| 11 | Erros na parte do dinheiro não ficam registrados; o aviso manda "ver os registros" que não existem. | `market/feed.py`, `engine/servico.py` | Imprimir o erro sempre; limitar só o aviso. |
| 12 | Simulação não liga sem internet quando há operação salva. | `engine/robo.py` `retomar` | Seguir e repor depois. |
| 13 | Simulação repete o número das ordens a mercado após reiniciar; o histórico mostra o lado errado. | `exchange/paper.py` | Salvar o próximo número. |

## Menores
14. Execução recuperada pode faltar no histórico.
15. SPQVJ pode ficar com uma compra só após um cancelamento sem resposta.
16. Proposta de Stop-Gain some depois de 50 avisos mais novos.
17. SPQVJ sem saldo pede uma decisão que a tela não oferece.
18. Página Grade mostra 0,00 e 1 trilhão como stops no SPQVJ, em vez de "Sem".
19. Quatro opções do `.env.example` não fazem nada (`AUTO_CONVERT_PROFIT`, `TELEGRAM_PAUSA_BOTAO`, `FEE_MODE`, `BINANCE_TESTNET`).
20. A simulação guarda e regrava todas as ordens a cada atualização; fica lenta com o tempo.
21. `npm run dev` quebra a página Cenário (falta `/cenario` no proxy).
22. O `.env` pode ser lido por outras contas deste Mac: `chmod 600 .env`.

Não foi achado vazamento de chave ou token.

## Pode apagar ou simplificar (250 a 300 linhas)
- As quatro opções mortas do item 19.
- Funções usadas só em testes (`para_decimal`, `atr`, `volatilidade`, `moeda_total`) e `candles.INTERVALOS`.
- O experimento das 4 grades: `compra_fixa_usdt`, `relatorio_multigrade.py`, `test_multigrade.py`.
- `engine/runner.py` quase repete o `Robo`.
- Juntar o tratamento repetido em `comandos.py`.

## Não verificado (na auditoria original)
Testnet, Telegram e IA ao vivo; a tela num navegador; `Grafico.jsx`, `styles.css` e DESIGN.md; alguns scripts de relatório; vulnerabilidades de dependências; uso por vários dias.

## Ordem sugerida
1 e 2 juntos, depois 3, 4, 5, 6 e 8. Os itens 1 a 6 antes da Fase 12.
