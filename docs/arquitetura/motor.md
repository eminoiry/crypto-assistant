# Motor

Voltar: [ARCHITECTURE.md](../../ARCHITECTURE.md)

## Robô (`backend/engine/robo.py` `Robo`)

- Roda sem grade ("ocioso"): o feed grava velas e `preco_atual` sai delas.
- `iniciar(d)`: valida de novo (par, estratégia, espaço ≤ `ESPACO_MAX`, dados frescos) e monta a grade. Recusa se há operação fora de `PARADO`.
- Carteira da simulação: `paper_carteira`, padrão `CARTEIRA_PADRAO`. Taxa: `TAXA_PAPER`.
- `ligar_feed` define `dados_ok`: `Feed.atualizado()` (90 s). Na Testnet, também `recente()` e `conferido`.
- `montar_feed` liga `Gravador` + `ao_vela` ao `Feed`. Ao conectar roda `sincronizar`, depois `repor`.
- `retomar` (partida com operação salva): avisa o tempo desligado. Na simulação, repassa as velas perdidas (`repor_perdidas`, só fechadas e novas, na ordem de `backtest.caminho`). Na Testnet não repassa.
- `marcar_inicio`: operação nova ignora velas anteriores ao início.

## Atomicidade e recarga

- `Robo.atomico`: se algo lançar exceção dentro do bloco, chama `recarregar`.
- `Robo.recarregar`: `rollback`, relê corretora, estratégia e `converter_lucro` do banco. Se a releitura falhar, o próximo `atomico` tenta antes de fazer qualquer coisa.
- **Volta ao último commit, não ao início do bloco.** Há commits no meio:
  - `GridBase._gravar` em `iniciar`, `decidir`, `parar_tudo` e `tick`;
  - `salvar` dentro de `_mercado`, antes de enviar ordem a mercado na Testnet;
  - a marcação prévia de comandos `NAO_REPETIR` em `consumir`.
- `GridBase.salvar(depois=...)` grava corretora e `bot_state` (e o que `depois` fizer) numa transação.
- `_gravar` marca o fim de um passo completo. Não chamar no meio de uma conta.
- `rodar_robo.py` trata SIGINT/SIGTERM no laço: não interrompe uma conta.

## Comandos (`backend/engine/comandos.py`)

- `consumir` roda por relógio (1,5 s), mesmo sem preço. Um comando por vez.
- Tipos: `TIPOS`. `EXIGEM_OPERACAO` levam o número da operação; operação antiga é rejeitada.
- `EXIGEM_DADOS_FRESCOS` são recusados com dados velhos.
- `NAO_REPETIR` (`decidir`, `vender_mesmo_assim`) são marcados antes de executar, com resultado "interrompido".
- Exceção inesperada: recarrega, marca como falho e avisa `erro_interno`.
- A confirmação de ações perigosas existe na tela. `_aplicar` passa `confirmado=True`.

## Grade (`backend/strategies/grid_base.py` `GridBase`)

- Degraus −3..+3 em volta de P0; preço = `p0 * (1+espaco)^k` (`_preco`: compra arredonda para baixo, venda para cima).
- Cada ordem usa um terço da quantidade. Ordens iniciais: `_montar_grade`.
- Espaçamento precisa superar 2× a taxa. O padrão do app vem de `GRID_ESPACO` (1%); o `0.05` do construtor é só default.
- SL e SG: 4 degraus abaixo e acima de P0.
- `usdt_reservado` é conferido no início. Durante a operação o limite de compra é `_quote_livre` (USDT do robô fora de ordens).

### Execução (`processar`)

1. Registra o fill e move a carteira (`_mover`). Execução sem degrau (recompra, cancelada tarde) só entra na conta.
2. Só ordem completa (`EXECUTADA`) gera oposta. Primeiro `_fechar` todas, depois `_abrir_oposta`.
3. Venda em k → compra em k−1 com todo o USDT recebido. Compra em k → venda em k+1 só do necessário para recuperar o USDT (o resto é lucro em moeda).
4. Exceção: compra e venda no mesmo giro formam par e voltam aos mesmos degraus.
5. Degrau ocupado: `_degrau_livre` procura do lado sem prejuízo; se não houver, evento `ordem_sem_degrau` e a grade fica com menos ordens.

### Pendentes e pausa

- `_colocar`: pausado, dados velhos ou recusa da corretora → ordem vira `pend` e `ao_preco` tenta de novo.
- A recompra limite (`ordem_avulsa`) e as ordens a mercado não passam por `_colocar`.
- `pausar` → `recolher`: cancela as ordens da grade, que viram pendentes. Parte executada gera a oposta. `retomar_criacao` libera. Durante a pausa SL e SG continuam vigiando, mas nada é vendido nem comprado (D-007; ver [stops](#stop-loss-e-stop-gain)).
- `parar_tudo`: cancela tudo, inclusive a recompra limite, expira a proposta de SG e fica `PARADO`.
  - Só diz "Todas as ordens foram canceladas" se a corretora confirmar; senão o aviso `parada_emergencia` diz que não confirmou.
  - Recompra não confirmada continua em `ordem_avulsa`: o robô **não** tenta de novo sozinho; o usuário cancela pelo app (`cancelar_recompra`).
  - Ordem com cancelamento confirmado vira `CANCELADA` em `orders`, inclusive a recompra.
- `invariante_ok` é conferido no backtest, nos testes e em `relatorio_simulacao.py`, não ao vivo.

## Stop-Loss e Stop-Gain

- Só agem quando chega preço (`ao_preco`): robô desligado não protege. Estados: `PAUSADO_SL`, `ENCERRADO_SG`.
- `_stop_loss`: cancela e espera. Não vende.
- `_stop_gain`, nesta ordem:
  1. cancela, encerra e calcula o resultado (`resultado_sg`);
  2. grava o aviso `stop_gain` **antes** da venda, porque `_mercado` salva o estado no meio (Testnet): uma queda ali não perde nem repete o aviso;
  3. vende o lucro só se `converter_lucro` estiver ligado, a [regra](#converter-lucro) permitir e o robô **não** estiver pausado. Venda recusada gera `conversao_falhou`.
- Os dois, e `parar_tudo`, expiram a proposta de subir o SG (`_expirar_proposta`; só o `Agressivo` tem).
- Decisões (`opcoes_decisao`, `decidir`): `manter`, `vender` (só após SL, `_a_vender`), `recomprar_mercado`, `recomprar_limite`, `reiniciar`.
- Recompra usa só o USDT gerado pelas vendas (`quote_robo - quote_total0`).
- `reiniciar` (e a volta automática do SPQVJ): quantidade por `_plano_reinicio`, que **não** usa a moeda parada; mantém o acumulado. O que a grade nova não usar continua sendo moeda da operação (`manter_parada`): só o "Iniciar operação" do usuário define o que fica parado.
- Recompra a mercado é recusada com uma recompra limite aberta.

## Converter lucro

- Chave `converter_lucro`, começa desligada.
- Vende no SG só se o lucro da operação **e** o total forem positivos; no máximo o menor dos dois, sem passar de `_a_vender` (a moeda parada fica fora). O "Vender mesmo assim" tem o mesmo limite (D-037).
- Com a chave ligada, robô pausado também bloqueia (com ela desligada não há bloqueio nem oferta): `resultado_sg["conversao_bloqueada"]` guarda o motivo (`robô pausado` ou lucro não positivo).
- Bloqueado: `opcao_vender_mesmo_assim` / `vender_mesmo_assim`, só a pedido do usuário, limitado a `base_robo`. Com os dois lucros positivos (bloqueio por pausa) oferece o menor; com um só, o positivo.
- A oferta sai **antes** do envio da venda; só volta se a corretora recusar com clareza (`SemResposta` não a devolve).

## Aporte e moeda parada (`GridBase.iniciar`, `reinicio=True`)

- Nova operação herda carteira e histórico (`herdar`).
- Se pede mais que o robô tem, a diferença sai da conta, entra em `base_robo`/`quote_robo` e também em `base_total0`/`quote_total0`: não conta como lucro. Evento `aporte`. Prévia na tela: `leitura.aporte`.
- A primeira operação não é aporte.
- `parada`: moeda do robô que a operação não usa; "vender" após SL não a toca.
- `iniciar` recusa enquanto `ex.sem_desfecho` (ordem aberta ou pedido sem resposta).
- `iniciar` salva a operação com os degraus pendentes **antes** de enviar (`_enviar_iniciais`): queda no meio continua o início (D-035). É a exceção a não salvar no meio de uma conta.
- `_colocar` recusa venda acima de `_base_livre` (`base_robo` − `parada` − vendas abertas): última defesa contra venda em dobro.
- Ordem redescoberta (`ex.tomar_recuperadas`): `processar` a registra e a religa ao degrau pendente de mesmo lado e preço; `_colocar` a adota em vez de criar outra.

## Métricas

- `lucro_em_moeda`: patrimônio − só segurar o capital desta operação. `lucro_total_em_moeda`: desde a primeira.
- `operacao_id` = `hist["operacoes"]`.
- Painel: `painel.lucro_da_grade` (FIFO) separa lucro realizado do flutuante.

## Estratégias (`ESTRATEGIAS`)

Ganchos: `_n_compras`, `_montar_grade`, `_extra`, `_restaurar_extra`, `_novo_inicio`.

| Classe | Diferença |
|---|---|
| `Conservador` | A própria `GridBase`. |
| `Agressivo` | `_subir_sl`: cada marco +1..+3 sobe o SL um degrau; nunca desce. SG só sobe com aprovação (`propor_subida_sg`, `responder_proposta`). |
| `Spqvj` | Só 2 compras (−1, −2), nenhuma venda, sem SL/SG. |

`Spqvj`:

- Preço toca +1 (ordem só no sistema): `_reposicionar` cancela, confirma e recria mais acima.
- Toca −2: `_voltar_conservador` cancela e monta a grade 3+3 no preço atual, mantendo o acumulado. O nome salvo passa a `conservador`.
- Sem saldo para a grade: `PARADO`, evento `spqvj_sem_saldo`. Sem poder trocar agora: `troca_pendente`.

A proposta de SG é disparada por `cenario.propor_sg`: agressivo operando, IA (não regras) vê alta, `correlacao.confirma_alta`, preço acima de P0, no máximo 1 por dia.
