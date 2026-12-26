# Corretoras

Voltar: [ARCHITECTURE.md](../../ARCHITECTURE.md)

## Interface (`backend/exchange/base.py`)

- `Exchange`: `regras`, `preco`, `taxa`, `ordem`, `saldo`, `criar_ordem`, `ordem_a_mercado`, `cancelar_ordem`, `ordens_abertas`; opcionais `reservar_mercado`, `drenar`.
- Tipos: `RegrasPar`, `Ordem`, `Execucao`. Erro: `ErroOrdem`.
- Síncrona. Usados também fora da interface: `definir_preco`, `salvar`, `carregar`, `saldo_preso`.
- `backend/exchange/__init__.py` `carregar(con, regras)` lê a corretora salva pelo modo do banco, sem rede nem chave (tela).

## Ciclo de vida da ordem

`ABERTA` → `PARCIAL` → `EXECUTADA`, ou `CANCELADA`.

1. `criar_ordem`: valida passo, mínimo e valor; recusa ordem que executaria na hora.
2. `GridBase._registrar_ordem` insere em `orders`.
3. Execução chega por `definir_preco` (simulação) ou pela fila `drenar` (Testnet).
4. `_registrar_fill` insere em `fills`; soma completa marca `EXECUTADA`.
5. Cancelamento: `recolher` e `Spqvj._cancelar_confirmando` só soltam o degrau com status confirmado. `_cancelar_todas` (SL, SG, parar) solta mesmo sem confirmação; na Testnet a limpeza de órfãs cancela o que sobrou.

Ordem a mercado: `GridBase._mercado` → `reservar_mercado` → salva → `ordem_a_mercado` → `_registrar_mercado`.

## Simulação (`paper.py` `PaperExchange`)

- Carteira virtual com saldo livre e preso.
- Taxa descontada da moeda recebida.
- `definir_preco` executa as limites cruzadas, ao preço da ordem.
- `executar_parcial` existe para testes.
- Estado em `settings.paper_state`; guarda as ordens abertas e as 200 últimas fechadas.

## Binance Testnet (`binance.py` `BinanceExchange`)

- Endereços fixos: `REST`, `WS`, `REST_VELAS`. Cenário e cotação BRL continuam usando a Binance pública de produção.
- `Api`: assina com HMAC; acerta o relógio (`acertar_relogio`, erro −1021). Erros não levam URL nem chave.
- Limites por pedido: GET 10 s, ordem a mercado 5 s, resto 2,5 s.
- Ordens `LIMIT_MAKER`; id próprio com `PREFIXO` (`ca-`).
- Taxa lida da conta (`taxa_da_conta`, pior caso), relida a cada 1 h.
- Partida: `rodar_robo.py` `preparar_testnet` → `ler_regras`, `carregar`, `conectar`, `salvar`. Sem resposta da Binance, espera (5 s dobrando até 60 s) e tenta de novo; recusa (chave errada, limite de pedidos) encerra. Enquanto espera não há tela, Telegram nem stops: só o registro.
- Na primeira conexão, negócios antigos da conta são ignorados (`_ultimo_trade`).
- Estado em `settings.binance_state`, salvo na mesma transação do robô.

### Sincronização (a cada 3 s)

- `buscar`: só rede, roda em outra thread. Lê abertas, depois negócios, depois conta.
- `aplicar`: roda no laço. Pode fazer rede (cancelar e consultar).
- `Robo.aplicar` descarta a foto se a corretora foi recarregada no meio. Entrega execuções à grade.
- `cor.problemas` → pausa o robô e avisa `corretora_divergente`.
- `cor.recuperadas` → ordens nossas redescobertas são registradas em `orders`.
- Ordem com `PREFIXO` aberta que a grade não referencia é cancelada (órfã).
- Ordem que sumiu sem negócios é marcada cancelada e vira problema.
- Sem resposta por 30 s (`FRESCO_S`): `recente()` falso; `Robo.vigiar_corretora` avisa na queda e na volta.
- `conferido` é falso após `carregar` ou `recarregar`: nada é criado até a primeira conferência.

## Pedido sem resposta

- `Api` lança `Incerto` em timeout, 5xx, 408 ou códigos −1006/−1007. `Recusa` é negativa clara.
- O id fica em `_incertas` e liga `_bloqueado`: nada novo é criado. **Nunca repetir sem conferir.**
- Ordem a mercado nunca é reenviada. Ordem limite da grade fica `pend` e é recriada depois que a conferência libera `_bloqueado`.
- Ordem a mercado: o id é reservado e salvo **antes** do envio, para sobreviver a uma queda.
- `aplicar` resolve: se a ordem está aberta, cancela e confirma no giro seguinte; se executou, espera os negócios (`_recuperar`); senão, libera.
- "Não existe" só vale depois de `PRAZO_INCERTO_MS` (o pedido ainda pode chegar dentro do `recvWindow`).
- A ordem a mercado sem confirmação lança `SemResposta` (a grade não a trata como recusa).
- Cancelamento só vira `CANCELADA` quando os negócios lidos somam o `executedQty`.
- Consultas feitas dentro do laço usam `CURTO_S`.
- Ordem com execução cujos negócios são todos anteriores ao cursor (banco apagado ou trocado) nunca chegaria: `_de_antes_deste_banco` libera e avisa (D-036). O mesmo vale para a ordem com negócios antes e depois do cursor, quando todos já foram lidos: ela é encerrada e só a parte deste banco entra na conta.
- Execução parcial de ordem a mercado vira problema.

## Reinício mensal da Testnet

- `_conferir_reinicio_da_testnet`: se o último negócio da conta é menor que o cursor, zera `_ultimo_trade`, `_numero` e `_mercado_ids`.
- É chamado em `conectar` e quando uma ordem some de forma anormal. Zerou: entra em `problemas`, então o robô pausa e avisa. Sem ordem aberta, isso só é visto na próxima partida.
- A carteira do robô (`base_robo`, `quote_robo`) **não** é refeita: o usuário precisa conferir.
