# Assistente de Grid Trading BTC/USDT

Robô de grid para uma pessoa só, rodando no seu computador, com tela no navegador. O objetivo é juntar **mais BTC**, não mais dólar.

Opera em **simulação** (padrão) ou na **Binance Testnet** (dinheiro fictício). **Não há modo com dinheiro real.** Nada aqui é recomendação de investimento.

## O que precisa

Python 3 e Node.js.

## Instalar

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd frontend && npm install && npm run build && cd ..
```

## Ligar

```bash
python scripts/rodar_robo.py
```

A tela abre em http://127.0.0.1:8000. A estratégia é escolhida ao iniciar a operação:

- **Conservador:** grade de compras e vendas, para mercado de lado.
- **Agressivo:** a mesma grade, com o Stop-Loss subindo a cada degrau conquistado.
- **SPQVJ:** para alta forte; só compra nas quedas e acompanha a subida sem vender.

## Telegram (opcional)

1. Crie um bot com o @BotFather e coloque o token em `TELEGRAM_BOT_TOKEN` no `.env`.
2. Mande `/start` ao bot, rode `python scripts/telegram_chat_id.py` e copie o número para `TELEGRAM_CHAT_ID`.
3. Teste com `python scripts/testar_telegram.py` (envia uma mensagem de verdade) e reinicie o robô.

## Binance Testnet (opcional)

1. Crie uma chave do tipo HMAC em https://testnet.binance.vision.
2. No `.env`, preencha `BINANCE_API_KEY` e `BINANCE_API_SECRET` e mude para `TRADING_MODE=testnet`.
3. Reinicie. A Testnet usa um banco separado, cobra taxa zero e é zerada cerca de uma vez por mês.

## Notícias e cenários (opcional)

Por padrão a análise é feita só por regras sobre o gráfico. Para usar o Gemini, preencha `GEMINI_API_KEY` e escolha em Ajustes. São enviados só manchetes e preços.

## Rede de casa (opcional)

Com `APP_SENHA` no `.env` (8 ou mais caracteres), `python scripts/rodar_robo.py --host 0.0.0.0` libera a tela para outros aparelhos da sua rede. `SAUDE_HORAS=1` manda um resumo por hora no Telegram. **Não exponha na internet.**

## Antes de usar

- O Stop-Loss **não é uma ordem guardada na Binance**: só funciona com o robô ligado e com internet.
- O Stop-Loss cancela as ordens e para; não vende por você.
- O SPQVJ não tem Stop-Loss nem Stop-Gain.
- Em alta forte, a grade termina com menos BTC do que simplesmente guardar.
- O `.env` nunca vai para o Git. Nunca habilite saque na chave da Binance.
