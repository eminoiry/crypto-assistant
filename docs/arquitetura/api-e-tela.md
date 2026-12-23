# API, tela e avisos

Voltar: [ARCHITECTURE.md](../../ARCHITECTURE.md)

## Rotas (`backend/api/main.py`)

| Rota | Função |
|---|---|
| `GET /health` | Vivo e modo. |
| `GET /estado` | Tudo da tela num pedido (`leitura.estado`). |
| `GET /carteira` | Painel (`painel.montar`). |
| `GET /historico`, `GET /curva` | Execuções e curva do ganho. |
| `GET /sugestao` | Valores para iniciar e prévia do aporte. |
| `GET /velas` | Velas, Bollinger, suportes e resistências (503 se indisponível). |
| `GET /notificacoes`, `POST /notificacoes/lidas`, `POST /notificacoes/{id}/lida` | Avisos. |
| `POST /comandos`, `GET /comandos/{id}` | Inserir comando e ler o resultado. |
| `POST /operacao/iniciar` | Valida (`Iniciar`) e insere o comando `iniciar`. |
| `PUT /config/carteira-paper` | Só antes da primeira operação. |
| `GET/PUT /config/telegram-niveis` | Níveis enviados. |
| `GET /cenario`, `POST /cenario/atualizar`, `PUT /config/cenario` | Relatório, pedido de atualização, IA e resumo diário. |

- Se `frontend/dist` existe na partida, é servido em `/`.
- Rota nova: incluir o prefixo em `rotas` de `frontend/vite.config.js` (proxy do modo dev).

## Segurança

- Sem `APP_SENHA`: sem login, só para a própria máquina (uvicorn em `127.0.0.1`).
- Com `APP_SENHA` (D-040): senha HTTP Basic em tudo, qualquer nome de usuário; abre na rede com `--host 0.0.0.0`. O pedido que muda algo precisa vir da própria página. Sem HTTPS: só rede de casa.
- `TrustedHostMiddleware`: só `127.0.0.1` e `localhost` (contra DNS rebinding).
- `so_desta_maquina`: pedido que não é GET/HEAD com `Origin` de outro host recebe 403.
- Não abrir CORS nem escutar em outro endereço.
- Texto de fora (RSS, IA) é limitado e validado (`coleta.ler_rss`, `calendario.ler`, `ia.validar`). Toasts usam `textContent`.
- À IA vão só manchetes, números de mercado e agenda; nunca saldo ou operação.

## Telas (`frontend/src/`)

| Arquivo | Conteúdo |
|---|---|
| `App.jsx` | Navegação, modos Básico/Avançado, barra de ação, diálogos. |
| `Paginas.jsx` | Cartões do Início; Carteira, Avisos, Grade, Histórico, Cenário; `Decisao`, `Propostas`. |
| `Iniciar.jsx` | Formulário de nova operação. |
| `Config.jsx` | Ajustes. |
| `Grafico.jsx` | Gráfico de velas em SVG. |
| `toasts.js` | Pilha de avisos na tela. |
| `api.js` | `get`, `post`, `put`, `enviarComando` (espera o resultado até ~20 s). |
| `ui.jsx` | `useConsulta`, `useRota` (hash), `useTema`, `useModo`, `Dialogo`, ícones. |
| `format.js`, `eixo.js`, `nivel.js` | Formatação, escala do gráfico, preço dos cenários. |

- Básico: Início, Carteira, Avisos, Ajustes. Avançado soma Grade, Histórico, Cenário. No celular a chave fica em Ajustes (D-039).
- Números chegam como texto; a tela não calcula dinheiro.
- Regras visuais: [DESIGN.md](../../DESIGN.md).

## Avisos

- Quem gera: `GridBase._evento`, `Robo.evento`, `cenario.resumo_diario`. Tudo vai para `events`; o app lê a tabela.
- Níveis: `critico`, `importante`, `informativo`.
- `central.rotear` marca `telegram_estado`. Níveis: os escolhidos no app; sem escolha, `TELEGRAM_NIVEIS` do `.env` (a tela, em `leitura.estado`, mostra o mesmo padrão). `SEMPRE_TELEGRAM` (`alta_forte`) ignora o filtro.
- `servico.monitorar` (30 s): `heartbeat`, pior queda, curva, `feed_sem_dados`/`feed_reconectou`.
- Erro interno em tarefa: no máximo 1 aviso por hora por tarefa e tipo.
- Robô "ativo" = `heartbeat` há menos de 90 s (`painel.ROBO_ATIVO_S`).

## Telegram (`backend/notifications/telegram.py`)

- Ligado só com token e chat id no `.env`.
- Atende só o chat autorizado.
- Único botão: Pausar robô (nos avisos de `central.COM_BOTAO_PAUSAR`), com confirmação de uso único que vence em 5 min. Insere o comando `pausar`.
- Fila: queda de rede não gasta tentativa (espera crescente até 5 min); respeita 429; desiste após 24 h ou 5 erros HTTP. Aviso que sai atrasado (mais de 2 min) leva a hora em que aconteceu.
- O token fica na URL: erros guardam só o tipo, e o log do `httpx` é silenciado.

## Cenário (`backend/analysis/cenario.py` `ciclo`)

- A cada 4 h, ao trocar de IA ou a pedido. IA que falhou: nova tentativa na partida e a cada 15 min; o relatório sai por regras.
- Provedor `nenhum` (padrão) ou `gemini`.
- Resumo diário após as 8h de Brasília (`resumo_diario`).

## Rodar e testar

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
.venv/bin/python scripts/rodar_robo.py      # http://127.0.0.1:8000
.venv/bin/python -m pytest -q
cd frontend && npm run build
```

- Dev da tela: `cd frontend && npm run dev` (API precisa estar em `:8000`).
- Só a API: `.venv/bin/uvicorn backend.api.main:app`.
- Testes da tela: `node frontend/src/<nome>.test.mjs` (não há script no `package.json`).
- Variáveis: ver `.env.example`. `rodar_robo.py` age conforme o `.env` ([scripts](../../ARCHITECTURE.md#scripts-cuidado-alguns-agem-de-verdade)).
