# 9. Contribuições da equipa

> Responsáveis: todos. O enunciado pede as principais tarefas de cada membro e o esforço associado.

Os números de tarefas vêm de `metricas/tarefas.csv` (66 linhas, issues e PRs até 07/12/2026; "membro" é o `responsavel`, o autor do PR, que supervisionou o agente; ver 8.1). Uma linha pode fechar várias issues, por isso o número de tarefas não é o número de issues. Quando o autor do PR difere do plano, a tarefa conta a quem fez o PR (por exemplo, #87, #88 e #90 estavam no plano do Tomás e são PRs do Diogo; #89 estava no plano do Tomás e é PR do Bernardo). O esforço é uma estimativa feita por cada membro no fim do projeto, porque não houve registo contínuo do tempo (ver 8.1); inclui o trabalho com o agente, a revisão, as provas e as reuniões.

| Membro | S1 | S2 | S3 | S4 | Total | Esforço estimado | Áreas principais |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Diogo Santos | 6 | 5 | 11 | 13 | 35 | 63 h | Infraestrutura e CI/CD: VMs e runners, produção, promoção, migrações, blue-green, HTTPS, Prometheus e Grafana em dev (#74). Testes de sistema, de falha e de carga, simulador de validador, Web App de validação e tema/menu, métricas, relatório (partes 1, 5, 6, 7 e 8 e pressupostos) |
| Bernardo Esperança | 3 | 6 | 7 | 4 | 20 | 40 h | Core: modelo de dados, RF-03 a RF-06, RF-08 a RF-13 e RF-15 a RF-18, perturbações, outbox, lotação. Notificações: esqueleto, subscrições, envio. Monitorização em produção (Prometheus e Grafana, #139). Web App das linhas, da gestão da rede, das subscrições e da lotação; testes de integração do Core e ponta a ponta; relatório (partes 2 e 3) |
| Tomás Neto | 4 | 6 | 1 | 0 | 11 | 35 h | Bilhetes: base de dados, tipos, compra com idempotência, BilheteEmitido, validação (RF-30 a RF-35). Keycloak e JWT; esqueleto da Web App, login, compra e "os meus bilhetes"; relatório (parte 4) |

Total por semana: S1 13, S2 17, S3 19, S4 17 (somas das colunas; a S1 e a S2 incluem linhas sem PR, como a criação das issues e a #60). Esforço estimado total: 138 h.

## Contribuição de cada membro

**Diogo Santos.** Responsável pela infraestrutura, pela pipeline e pela operação. Criou as VMs de desenvolvimento e de produção com os runners, a pipeline CI/CD por serviço (cobertura mínima de 70%, testes de sistema e ponta a ponta no CI) e o ID de correlação com logs em JSON. Montou a produção: compose, nginx, segredos, migrações versionadas, promoção com blue-green e rollback, e HTTPS pelo plano B. Fez também o Prometheus e o Grafana em dev (#74), os testes de falha e de carga, e o RF-07 e o RF-14 na onda 3. No relatório escreveu as partes 1, 5, 6, 7 e 8 e reconstruiu as métricas do processo.

**Bernardo Esperança.** Responsável pelo Core e pelas Notificações. Escreveu as issues da onda 1 do Core, o modelo de dados (horários, viagens e perturbações) e o esqueleto das Notificações. Implementou a consulta da rede e dos horários (RF-03 a RF-06 e RF-08; o RF-07 e o RF-14 foram do Diogo na onda 3), as perturbações com o evento `PerturbaçãoAlterada` pelo padrão outbox (RF-10 a RF-13), a gestão da rede pelo staff (RF-15 a RF-18), a lotação (RF-40 a RF-42 e RF-44), e as subscrições e o envio de notificações sem duplicados (RF-52 a RF-54 e RF-60 a RF-62), com as páginas correspondentes na Web App. Fez a monitorização em produção (Prometheus e Grafana, #139). Fez os testes de integração do Core e os testes ponta a ponta com Playwright. No relatório escreveu as partes 2 e 3, incluindo a tabela final de rastreabilidade.

**Tomás Neto.** Responsável pelo Bilhetes, pela identidade e pela base da Web App. Escreveu as issues da onda 1 do Bilhetes e da identidade, montou a base de dados do Bilhetes e configurou o Keycloak (realm, papéis e cliente da Web App). Criou o esqueleto da Web App (React, Vite, ESLint, Dockerfile e pipeline). Implementou os tipos de bilhete (RF-21), a compra com chave de idempotência e o evento `BilheteEmitido` (RF-22 a RF-26), as contas e a validação do token JWT (RF-50 e RF-51), e a validação de bilhetes com o evento `BilheteValidado` (RF-30 a RF-35), com as páginas de login e de compra na Web App e os testes de integração do Bilhetes. No relatório escreveu a parte 4.
