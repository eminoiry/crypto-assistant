# Resultados do backtest (velas de 1 h, BTC/USDT, 0,3 BTC + USDT = 0,3 × preço inicial, grade 1%)

Ganho = patrimônio final − o que teria só segurando, **em BTC**, medido até o FIM do período (se o robô parou antes, segura o que tem). Reinícios não zeram nada.
'Segurar capital' = 0,3 BTC + USDT parado (numa alta enorme o USDT parado perde muito em BTC). 'Tudo em BTC' = comprar BTC com o USDT no 1º dia e segurar: a comparação mais dura.
Velas de 1 h ainda escondem o que acontece dentro da hora (vários degraus de 1% podem caber numa vela): os ciclos reais seriam outros.
Com 1%, o Stop-Loss fica a cerca de 4% do início: em "parar", o teste costuma terminar cedo.
**Leia a coluna 'Terminou':** quando a grade para nos primeiros dias, o ganho do período mede sobretudo a carteira que sobrou parada, não a grade.

| Período | Taxa | Após SL/SG | Preço ini → fim | Ganho vs segurar capital (BTC) | Ganho vs tudo em BTC | Ciclos | Reinícios | Taxas pagas | Pior queda (em BTC) | Pior queda (em USDT) | Terminou |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.10% | parar | 6412 → 58741 | +0.2684 | +0.0011 | 1 | 0 | 0.00040 BTC, 1 USDT | 0.9% | 28.7% | PAUSADO_SL em 2020-04-01 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.10% | reiniciar | 6412 → 58741 | +0.2708 | +0.0035 | 5 | 4 | 0.00047 BTC, 1 USDT | 0.5% | 28.8% | PAUSADO_SL (sem saldo para reiniciar) em 2020-04-02 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.00% | parar | 6412 → 58741 | +0.2689 | +0.0016 | 1 | 0 | 0.00000 BTC, 0 USDT | 0.9% | 28.7% | PAUSADO_SL em 2020-04-01 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.00% | reiniciar | 6412 → 58741 | +0.2715 | +0.0042 | 5 | 4 | 0.00000 BTC, 0 USDT | 0.5% | 28.8% | PAUSADO_SL (sem saldo para reiniciar) em 2020-04-02 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.10% | parar | 16542 → 71280 | -0.2283 | -0.4587 | 1 | 0 | 7 USDT, 0.00010 BTC | 77.2% | 0.3% | ENCERRADO_SG em 2023-01-09 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.10% | reiniciar | 16542 → 71280 | +0.1312 | -0.0992 | 9 | 5 | 41 USDT, 0.00242 BTC | 16.9% | 21.7% | PAUSADO_SL (sem saldo para reiniciar) em 2023-01-14 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.00% | parar | 16542 → 71280 | -0.2280 | -0.4584 | 1 | 0 | 0 USDT, 0.00000 BTC | 77.1% | 0.3% | ENCERRADO_SG em 2023-01-09 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.00% | reiniciar | 16542 → 71280 | +0.1358 | -0.0946 | 9 | 5 | 0 USDT, 0.00000 BTC | 16.2% | 21.7% | PAUSADO_SL (sem saldo para reiniciar) em 2023-01-14 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.10% | parar | 19120 → 3229 | -1.4281 | +0.0485 | 17 | 0 | 0.00201 BTC, 32 USDT | 2.5% | 82.6% | PAUSADO_SL em 2017-12-18 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.10% | reiniciar | 19120 → 3229 | -1.4569 | +0.0197 | 17 | 1 | 0.00201 BTC, 32 USDT | 2.5% | 83.4% | PAUSADO_SL (sem saldo para reiniciar) em 2017-12-18 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.00% | parar | 19120 → 3229 | -1.4242 | +0.0524 | 17 | 0 | 0.00000 BTC, 0 USDT | 2.4% | 82.6% | PAUSADO_SL em 2017-12-18 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.00% | reiniciar | 19120 → 3229 | -1.4532 | +0.0234 | 17 | 1 | 0.00000 BTC, 0 USDT | 2.4% | 83.4% | PAUSADO_SL (sem saldo para reiniciar) em 2017-12-18 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.10% | parar | 61300 → 16542 | +0.8376 | +1.6492 | 6 | 0 | 0.00060 BTC, 55 USDT | 30.8% | 1.6% | ENCERRADO_SG em 2021-11-02 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.10% | reiniciar | 61300 → 16542 | -0.8183 | -0.0066 | 9 | 1 | 0.00148 BTC, 74 USDT | 3.5% | 77.2% | PAUSADO_SL (sem saldo para reiniciar) em 2021-11-03 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.00% | parar | 61300 → 16542 | +0.8399 | +1.6516 | 6 | 0 | 0.00000 BTC, 0 USDT | 30.8% | 1.6% | ENCERRADO_SG em 2021-11-02 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.00% | reiniciar | 61300 → 16542 | -0.8156 | -0.0039 | 9 | 1 | 0.00000 BTC, 0 USDT | 3.3% | 77.2% | PAUSADO_SL (sem saldo para reiniciar) em 2021-11-03 |
| Lateral (2025-01-15 → 2026-01-14) | 0.10% | parar | 96561 → 96952 | +0.0053 | +0.0041 | 1 | 0 | 39 USDT, 0.00010 BTC | 40.6% | 0.2% | ENCERRADO_SG em 2025-01-15 |
| Lateral (2025-01-15 → 2026-01-14) | 0.10% | reiniciar | 96561 → 96952 | -0.0241 | -0.0253 | 10 | 2 | 157 USDT, 0.00182 BTC | 6.1% | 34.8% | PAUSADO_SL (sem saldo para reiniciar) em 2025-01-19 |
| Lateral (2025-01-15 → 2026-01-14) | 0.00% | parar | 96561 → 96952 | +0.0058 | +0.0046 | 1 | 0 | 0 USDT, 0.00000 BTC | 40.6% | 0.2% | ENCERRADO_SG em 2025-01-15 |
| Lateral (2025-01-15 → 2026-01-14) | 0.00% | reiniciar | 96561 → 96952 | -0.0207 | -0.0219 | 10 | 2 | 0 USDT, 0.00000 BTC | 5.8% | 34.8% | PAUSADO_SL (sem saldo para reiniciar) em 2025-01-19 |
