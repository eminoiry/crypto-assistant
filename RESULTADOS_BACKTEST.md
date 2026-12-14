# Resultados do backtest (velas diárias, BTC/USDT, 0,3 BTC + USDT = 0,3 × preço inicial, grade 5%)

Ganho = patrimônio final − o que teria só segurando, **em BTC**, medido até o FIM do período (se o robô parou antes, segura o que tem). Reinícios não zeram nada.
'Segurar capital' = 0,3 BTC + USDT parado (numa alta enorme o USDT parado perde muito em BTC). 'Tudo em BTC' = comprar BTC com o USDT no 1º dia e segurar: a comparação mais dura.
Velas diárias escondem as oscilações do dia: os ciclos reais seriam MAIS que os mostrados aqui.

| Período | Taxa | Após SL/SG | Preço ini → fim | Ganho vs segurar capital (BTC) | Ganho vs tudo em BTC | Ciclos | Reinícios | Taxas pagas | Pior queda (em BTC) | Pior queda (em USDT) | Terminou |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.10% | parar | 6412 → 58741 | -0.2495 | -0.5168 | 3 | 0 | 4 USDT, 0.00031 BTC | 86.7% | 3.6% | ENCERRADO_SG em 2020-04-29 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.10% | reiniciar | 6412 → 58741 | -0.0160 | -0.2833 | 50 | 8 | 55 USDT, 0.00417 BTC | 48.4% | 24.3% | PAUSADO_SL (sem saldo para reiniciar) em 2021-01-11 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.00% | parar | 6412 → 58741 | -0.2488 | -0.5162 | 3 | 0 | 0 USDT, 0.00000 BTC | 86.6% | 3.8% | ENCERRADO_SG em 2020-04-29 |
| Alta forte (extremo) (2020-04-01 → 2021-03-31) | 0.00% | reiniciar | 6412 → 58741 | -0.0078 | -0.2751 | 50 | 8 | 0 USDT, 0.00000 BTC | 47.1% | 24.3% | PAUSADO_SL (sem saldo para reiniciar) em 2021-01-11 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.10% | parar | 16542 → 71280 | -0.2233 | -0.4537 | 0 | 0 | 5 USDT | 76.2% | 0.1% | ENCERRADO_SG em 2023-01-14 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.10% | reiniciar | 16542 → 71280 | -0.0481 | -0.2785 | 36 | 6 | 108 USDT, 0.00319 BTC | 47.8% | 10.3% | operou até o fim |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.00% | parar | 16542 → 71280 | -0.2232 | -0.4536 | 0 | 0 | 0 USDT | 76.2% | 0.1% | ENCERRADO_SG em 2023-01-14 |
| Alta moderada (2023-01-01 → 2024-03-31) | 0.00% | reiniciar | 16542 → 71280 | -0.0417 | -0.2721 | 36 | 6 | 0 USDT, 0.00000 BTC | 46.8% | 10.4% | operou até o fim |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.10% | parar | 19120 → 3229 | -1.3038 | +0.1728 | 2 | 0 | 0.00050 BTC, 3 USDT | 4.4% | 78.5% | PAUSADO_SL em 2017-12-20 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.10% | reiniciar | 19120 → 3229 | -1.4251 | +0.0515 | 7 | 1 | 0.00061 BTC, 4 USDT | 0.0% | 81.9% | PAUSADO_SL (sem saldo para reiniciar) em 2017-12-22 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.00% | parar | 19120 → 3229 | -1.3032 | +0.1734 | 2 | 0 | 0.00000 BTC, 0 USDT | 4.4% | 78.5% | PAUSADO_SL em 2017-12-20 |
| Queda (extremo) (2017-12-17 → 2018-12-16) | 0.00% | reiniciar | 19120 → 3229 | -1.4242 | +0.0524 | 7 | 1 | 0.00000 BTC, 0 USDT | 0.0% | 81.9% | PAUSADO_SL (sem saldo para reiniciar) em 2017-12-22 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.10% | parar | 61300 → 16542 | -0.6861 | +0.1256 | 5 | 0 | 30 USDT, 0.00081 BTC | 5.7% | 69.9% | PAUSADO_SL em 2021-12-04 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.10% | reiniciar | 61300 → 16542 | -0.7486 | +0.0631 | 9 | 2 | 37 USDT, 0.00100 BTC | 5.7% | 72.7% | PAUSADO_SL (sem saldo para reiniciar) em 2022-01-05 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.00% | parar | 61300 → 16542 | -0.6848 | +0.1268 | 5 | 0 | 0 USDT, 0.00000 BTC | 5.7% | 69.9% | PAUSADO_SL em 2021-12-04 |
| Queda (bear 2022) (2021-11-01 → 2022-12-31) | 0.00% | reiniciar | 61300 → 16542 | -0.7471 | +0.0646 | 9 | 2 | 0 USDT, 0.00000 BTC | 5.7% | 72.6% | PAUSADO_SL (sem saldo para reiniciar) em 2022-01-05 |
| Lateral (2025-01-15 → 2026-01-14) | 0.10% | parar | 96561 → 96952 | +0.0570 | +0.0558 | 6 | 0 | 61 USDT, 0.00092 BTC | 4.4% | 31.0% | PAUSADO_SL em 2025-02-28 |
| Lateral (2025-01-15 → 2026-01-14) | 0.10% | reiniciar | 96561 → 96952 | +0.0711 | +0.0699 | 26 | 3 | 126 USDT, 0.00157 BTC | 4.4% | 29.2% | PAUSADO_SL (sem saldo para reiniciar) em 2025-11-14 |
| Lateral (2025-01-15 → 2026-01-14) | 0.00% | parar | 96561 → 96952 | +0.0585 | +0.0573 | 6 | 0 | 0 USDT, 0.00000 BTC | 4.4% | 31.0% | PAUSADO_SL em 2025-02-28 |
| Lateral (2025-01-15 → 2026-01-14) | 0.00% | reiniciar | 96561 → 96952 | +0.0739 | +0.0727 | 26 | 3 | 0 USDT, 0.00000 BTC | 4.4% | 29.2% | PAUSADO_SL (sem saldo para reiniciar) em 2025-11-14 |
