# Métricas da pipeline

Gerado por `python metricas/analisar.py` a partir de `metricas/dados/runs.json` (330 execuções, de 2026-11-04 a 2026-12-07). Não editar à mão.

A duração é `updatedAt − createdAt` da execução (inclui a espera por um runner). Contam-se só as execuções terminadas com sucesso ou falha.

## Por workflow

| Workflow | Execuções | Sucesso | Falha | Taxa de falha | Duração mediana (min) | p90 (min) |
| --- | --- | --- | --- | --- | --- | --- |
| Arranque da produção | 4 | 4 | 0 | 0.0% | 1.4 | 1.6 |
| CI/CD | 6 | 4 | 2 | 33.3% | 2.1 | 2.8 |
| CI/CD Bilhetes | 75 | 75 | 0 | 0.0% | 3.8 | 9.1 |
| CI/CD Core | 90 | 87 | 3 | 3.3% | 3.4 | 8.8 |
| CI/CD Notificações | 67 | 65 | 2 | 3.0% | 3.4 | 8.7 |
| CI/CD Web App | 68 | 66 | 2 | 2.9% | 3.8 | 9.3 |
| Monitorização da produção | 2 | 2 | 0 | 0.0% | 0.7 | 0.9 |
| Promover para produção | 16 | 13 | 3 | 18.8% | 1.2 | 1.5 |
| Rollback da produção | 1 | 1 | 0 | 0.0% | 1.0 | 1.0 |
| Teste do runner | 1 | 1 | 0 | 0.0% | 6.3 | 6.3 |
| **Total** | 330 | 318 | 12 | 3.6% |  |  |

## Deploys em dev

Os deploys em dev são o job `deploy-dev`, que só corre nas execuções `CI/CD*` na `main`. Os dados não trazem os jobs, por isso contam-se as execuções desses workflows na `main` por `push`: **152**, das quais **150** com sucesso e **2** com falha (falha em qualquer job, não só no deploy).

## Produção

| Workflow | Com sucesso | Com falha |
| --- | --- | --- |
| Arranque da produção | 4 | 0 |
| Promover para produção | 13 | 3 |
| Rollback da produção | 1 | 0 |

Os dados não dizem o serviço nem o SHA de cada promoção, nem se a falha foi uma prova de falha (`simular_falha`) pedida de propósito. O número de rollbacks automáticos não aparece aqui: fica no `historico-promocoes.jsonl` da VM, que não faz parte destes dados.

## Falhas por semana

Semanas ISO (segunda-feira indicada). As semanas S1 a S4 do plano não coincidem com semanas de calendário.

| Semana (segunda) | Execuções | Falhas | Taxa |
| --- | --- | --- | --- |
| 2026-11-02 | 10 | 2 | 20.0% |
| 2026-11-16 | 1 | 0 | 0.0% |
| 2026-11-23 | 80 | 4 | 5.0% |
| 2026-11-30 | 221 | 6 | 2.7% |
| 2026-12-07 | 18 | 0 | 0.0% |

## Execuções falhadas

| Data (UTC) | Workflow | Ramo |
| --- | --- | --- |
| 2026-11-05 15:52 | CI/CD | main |
| 2026-11-05 15:57 | CI/CD | main |
| 2026-11-27 13:00 | CI/CD Core | main |
| 2026-11-28 16:48 | CI/CD Web App | teste/34-cobertura-abaixo |
| 2026-11-29 11:25 | Promover para produção | main |
| 2026-11-29 11:29 | Promover para produção | main |
| 2026-12-02 22:48 | Promover para produção | main |
| 2026-12-03 15:59 | CI/CD Core | feat/93-lotacao |
| 2026-12-03 16:45 | CI/CD Notificações | feat/96-envio-notificacoes |
| 2026-12-03 16:53 | CI/CD Notificações | feat/96-envio-notificacoes |
| 2026-12-04 14:44 | CI/CD Core | feat/94-web-bernardo |
| 2026-12-04 15:35 | CI/CD Web App | main |
