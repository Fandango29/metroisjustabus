# 8. Evidência, métricas e análise crítica

> Responsável: Diogo. O enunciado pede: esforço de desenvolvimento, autonomia dos agentes e intervenção humana, iterações e retrabalho, defeitos e falhas de validação, resultados dos testes e da CI/CD, tarefas representativas, e onde os agentes foram eficazes, onde falharam e que práticas e mecanismos de validação ajudaram a detetar ou prevenir problemas.

Resultados dos testes na parte 5 e números das execuções na 6.6; aqui analisa-se o processo.

## 8.1 Dados e método

Há duas fontes, em `metricas/`: `tarefas.csv` (uma linha por tarefa) e `pipeline.md` (gerado por `analisar.py` a partir do histórico de execuções do GitHub).

**Falha de processo, dita com franqueza:** o registo contínuo das tarefas falhou. O `tarefas.csv` foi **reconstruído a 05/12/2026** a partir do plano de tarefas e do GitHub (issues, PRs e execuções). Consequências:

- Sem horas de início e de fim nem número de prompts por tarefa: não se mede a duração nem o esforço em horas, nem o tempo que o agente poupou. O esforço vê-se pelas iterações e pelo retrabalho; a parte 9 tem a estimativa em horas de cada membro, feita no fim.
- O registo dos prompts parou na issue #2; no fim recuperaram-se os de todas as sessões do Claude Code (`prompts/prompts-m3.md`, 4.2.4), sem contagem por tarefa.
- O retrabalho conta-se pelos PRs de correção que referem a issue (`Closes/Refs #N`); pode haver retrabalho por contar.
- Os `defeitos_revisao` vêm da memória de quem supervisionou, não de um registo da altura (lista na 8.5).
- Os dados da pipeline guardam só as últimas execuções e o resultado global, não os jobs.

**Regra fixa da autonomia** (por tarefa com PR): **alta** = sem falhas de pipeline, defeitos de revisão nem retrabalho; **média** = falhas ou defeitos corrigidos no próprio PR; **baixa** = retrabalho num PR posterior. É mecânica e severa.

**Atribuição das falhas:** uma falha num ramo conta ao PR desse ramo; na `main`, ao último PR integrado nos 30 minutos anteriores (pode atribuir mal). Sem PR nesse intervalo fica por atribuir (`Promover para produção` de 02/12 e as de 05/11). O ramo `teste/34-cobertura-abaixo` falhou de propósito e não conta.

**Limites:** 66 linhas até 07/12/2026, 60 com PR (as outras são trabalho manual nas VMs, criação de issues, a #60 sem PR e a #145, em curso). "Responsável" é o autor do PR. O agente é sempre o Claude Code, por isso **não há comparação entre agentes nem modelos**. `iteracoes` conta PRs, não rondas de conversa.

## 8.2 Autonomia e intervenção humana

Das 60 tarefas com PR: **41 de autonomia alta, 18 média e 1 baixa**.

| Semana | Alta | Média | Baixa | Total |
| --- | --- | --- | --- | --- |
| S1 | 8 | 1 | 0 | 9 |
| S2 | 13 | 3 | 0 | 16 |
| S3 | 8 | 10 | 1 | 19 |
| S4 | 12 | 4 | 0 | 16 |

| Membro | Alta | Média | Baixa | Total |
| --- | --- | --- | --- | --- |
| Diogo Santos | 21 | 11 | 0 | 32 |
| Bernardo Esperança | 13 | 5 | 1 | 19 |
| Tomás Neto | 7 | 2 | 0 | 9 |

![Figura 8.1 — Autonomia do agente por semana](figuras/tarefas-autonomia-por-semana.png)

*Figura 8.1 — Autonomia do agente por semana: tarefas com PR de autonomia alta, média e baixa, de S1 a S4.*

Com cuidado: a S3 concentra o trabalho de maior risco (migrações, blue-green, HTTPS, notificações, validação), e o Diogo ficou com a infraestrutura, onde o agente mais precisou de correção (17 dos 22 defeitos de revisão). Com tão poucas tarefas por pessoa, não se tiram conclusões sobre as pessoas.

**Defeitos de revisão vs. defeitos de pipeline.** O total é de **22 defeitos de revisão** (apanhados por humanos, em 14 tarefas) e **8 defeitos de pipeline** (execuções falhadas no ramo antes do merge, ou na `main` atribuídas à tarefa, em 6 tarefas).

| Membro | Defeitos de revisão | Defeitos de pipeline |
| --- | --- | --- |
| Diogo Santos | 17 | 3 |
| Bernardo Esperança | 3 | 5 |
| Tomás Neto | 2 | 0 |

![Figura 8.2 — Defeitos da pipeline e da revisão por responsável](figuras/tarefas-defeitos-por-pessoa.png)

*Figura 8.2 — Defeitos apanhados pela pipeline e na revisão humana, por responsável da tarefa.*

**A pipeline e os humanos apanham coisas diferentes**. Os defeitos humanos (17 no Diogo) são sobretudo de **plano e condições dadas**, anteriores a qualquer teste (restrições contrariadas, um IP antigo, uma afirmação sem prova); os da pipeline (5 no Bernardo) são de **mecânica de teste** (listas fixas desatualizadas, uma corrida na contagem do RabbitMQ, um input em falta).

**Retrabalho:** uma só tarefa precisou de um PR de correção depois do merge (#89, PR 108), a única de autonomia baixa. Pode haver retrabalho por contar (ver 8.1).

## 8.3 Pipeline

Dados de `metricas/pipeline.md` (330 execuções, de 04/11 a 07/12/2026; `runs.json` descarregado a 07/12). Depois de 05/12 houve **18 execuções, todas com sucesso**, a 07/12: 8 de CI/CD da #135 (4 no ramo `feat/135-metricas-final` e 4 na `main` depois do PR 136), 8 da #139 (4 em `feat/139-monitorizacao-prod` e 4 na `main` depois do PR 140) e 2 do `Monitorização da produção` (runs 47815544241 e 47816786172; 7.5). Os PRs da #137, #141 e #143 só mudaram documentação.

![Figura 8.3 — Execuções da pipeline por semana](figuras/pipeline-execucoes-por-semana.png)

*Figura 8.3 — Execuções da pipeline por semana, com sucesso e com falha.*

![Figura 8.4 — Duração das execuções por workflow](figuras/pipeline-duracao-por-workflow.png)

*Figura 8.4 — Duração das execuções por workflow, em minutos.*

![Figura 8.5 — Workflows de produção por semana](figuras/pipeline-promocoes-producao.png)

*Figura 8.5 — Workflows de produção por semana: promoções, arranques e rollbacks com sucesso, e falhas.*

| Workflow | Execuções | Falhas | Taxa de falha | Mediana (min) | p90 (min) |
| --- | --- | --- | --- | --- | --- |
| CI/CD (genérico, nov.) | 6 | 2 | 33,3% | 2,1 | 2,8 |
| CI/CD Bilhetes | 75 | 0 | 0,0% | 3,8 | 9,1 |
| CI/CD Core | 90 | 3 | 3,3% | 3,4 | 8,8 |
| CI/CD Notificações | 67 | 2 | 3,0% | 3,4 | 8,7 |
| CI/CD Web App | 68 | 2 | 2,9% | 3,8 | 9,3 |
| Promover para produção | 16 | 3 | 18,8% | 1,2 | 1,5 |
| Arranque da produção | 4 | 0 | 0,0% | 1,4 | 1,6 |
| Rollback da produção | 1 | 0 | 0,0% | 1,0 | 1,0 |
| Monitorização da produção | 2 | 0 | 0,0% | 0,7 | 0,9 |
| **Total** (inclui um teste do runner) | 330 | 12 | 3,6% | | |

- **Falhas por semana** (segunda-feira indicada): 2 em 10 (02/11), 0 em 1 (16/11), 4 em 80 (23/11), 6 em 221 (30/11 a 06/12) e 0 em 18 (07/12). A taxa desce de 20% para 2,7% à medida que o volume sobe.
- **Deploys em dev:** 152 execuções `CI/CD*` na `main` por `push`, 150 com sucesso e 2 com falha (em qualquer job).
- **Falhas depois de 02/12** (a 6.6 é de 02/12: 203 execuções, 6 falhas provocadas): **5, todas reais**: 47145164058 (03/12, Core, `feat/93-lotacao`); 47154345436 e 47155907362 (03/12, Notificações, `feat/96-envio-notificacoes`); 47357145410 (04/12, Core, `feat/94-web-bernardo`); 47366546133 (04/12, Web App, **na `main`**, o `tar` da #89, corrigido no PR 108).
- **Provadas de propósito vs. reais:** das 12 falhas, 7 foram provas pedidas (as 2 de 05/11, o smoke test simulado do Core a 27/11, o ramo `teste/34-cobertura-abaixo` a 28/11 e 3 promoções) e 5 reais, apanhadas pela pipeline (quatro antes do merge; a do `tar` já na `main`).
- **Produção:** 13 promoções com sucesso e 3 com falha (16 runs), 4 arranques e 1 rollback manual. As 3 falhas foram provas: rollback simulado a 29/11 (46257175517, #37), SHA falso (`1111…`) recusado a 29/11 (46257505243) e RNF-16 no blue-green a 02/12 (46988695833).
- **`historico-promocoes.jsonl`** (05/12), **16 registos**: `resultado` com 14 `sucesso` e 2 `rollback` provocados (29/11 e 02/12); `acao` (só depois do blue-green) com 12 `troca` e 1 `rollback_manual` de demonstração. Os dois campos não se somam.
- **Em produção não houve nenhuma promoção falhada por erro real.**
- **Duração** (com a espera por runner): nos CI/CD dos serviços, mediana de 3,4 a 3,8 min e p90 de 8,7 a 9,3 min.

A taxa de falha de 3,6% é baixa, mas **não mede a qualidade do código do agente**: a maior parte das correções aconteceu antes de a pipeline correr (plano, revisão, verificação local), e os testes de ponta a ponta e de sistema só correm na `main` (o caso da #89).

## 8.4 Onde o agente foi eficaz

- **#109 (testes de falha)** passou à primeira (4/4 na metro-dev) e a **#113** também (o erro local era a base do portátil desatualizada).
- **#115 (testes do RF-63 e do RF-64):** o agente **parou sozinho** ao detetar que o RF-19 estava só parcial, em vez de escrever testes por cima da lacuna ("testes honestos", `CLAUDE.md`).
- **#2:** confirmou as versões das imagens, não imprimiu segredos e avisou que o Keycloak em `start-dev` não guarda dados.
- **Provas reprodutíveis** (migrações, blue-green, falhas, carga), que qualquer membro pode voltar a correr; as tarefas de código em série (PRs 45 a 49 do Core, 64 a 67 do Bilhetes) tiveram autonomia alta.
- **#139 (monitorização em produção)** passou à primeira (prova 8/8; runs 47815544241 e 47816786172).
- No conjunto, **41 de 60** tarefas com PR em autonomia alta.

## 8.5 Onde falhou ou precisou de intervenção

Os mesmos tipos de falha repetem-se:

1. **Planos que contrariavam condições dadas:** #76, #77, #70 e #72.
2. **Afirmações sem prova ou tiradas da fonte errada:** #82, #95 e #131.
3. **Testes e dados fixos que envelheceram:** listas e JSON fixos e um input em falta no workflow das Notificações (#96), e uma corrida na contagem do RabbitMQ (#94 e #96).
4. **Referências desatualizadas e factos do ambiente:** #106, com o IP antigo (`.186`).
5. **Forma errada de um dado:** o `carga.js` na #117.
6. **Ferramenta não pedida:** #119.
7. **Retrabalho:** o `tar` da #89 no CI, depois do merge (PR 108).

Defeitos de revisão por tarefa (as 14 tarefas com `defeitos_revisao` > 0; os números somam 22):

| Tarefa | Defeitos | Quais foram |
| --- | --- | --- |
| #70 Paleta e menu | 2 | Plano com um `rgba` literal, que falharia o teste de CSS; plano sem dizer que o agente não pode arrancar o ambiente do utilizador |
| #72 Relatório parte 4 | 1 | Plano omitiu um ajuste pedido |
| #76 Migrações | 2 | 1.º plano a voltar a correr scripts "idempotentes" sobre dados de dev; checksums a falharem com CRLF |
| #77 Blue-green | 2 | Plano a alterar o `promover.sh` contra a condição dada; prova com a verificação de pedidos mínimos a precisar de ajuste |
| #82 Relatório 6 e 7 | 1 | Erro 500 em produção afirmado sem prova |
| #86 Validação | 1 | `criar-validador.sh` falhava o login de admin (passou a ler do contentor) |
| #88 Web App de validação | 1 | Menu "Conta" com botões mortos, apanhado no teste manual |
| #94 Web App subscrições, gestão e lotação | 1 | O mesmo menu "Conta" com botões mortos, apanhado no teste manual |
| #95 Relatório parte 3 | 1 | Afirmava que a pipeline bloqueia o merge sem verificar |
| #106 HTTPS | 4 | `NGINX_USER` em falta; `kcadm` com atributos vazios; prova a apontar a portas antigas; plano com o IP antigo `.186` |
| #117 Carga | 3 | `carga.js` com a forma da resposta errada; 0 bilhetes em dev; permissões do ficheiro no contentor |
| #119 Relatório | 1 | Ferramenta MCP de artifacts sem motivo (recusada) |
| #131 Relatório parte 2 final | 1 | Códigos de erro das rotas novas tirados do `CLAUDE.md` e não do código; apanhado na revisão e corrigido no mesmo PR |
| #141 Figuras no relatório e evidência da monitorização | 1 | O print do Prometheus mostrava a barra de marcadores pessoal do browser; apanhado na revisão e recortado no mesmo PR |

O RNF-07 falhou por 19 ms na prova da #117: é um resultado da prova, não um defeito, e não conta.

## 8.6 Controlos que funcionaram

| Controlo | O que apanhou (exemplos do projeto) |
| --- | --- |
| **Plan mode com revisão humana antes de implementar** | Os erros de plano da 8.5, antes de haver código: #76, #77, #70 (`rgba` literal que falharia o teste de CSS), #106 (IP antigo) |
| **Aprovação manual de cada edição** | #119: recusada a ferramenta MCP de artifacts; permitiu rever cada diff |
| **Regras do `CLAUDE.md`** (segredos, `.env`, sem compose no ambiente do utilizador) | #2: não imprimiu segredos. A falha da #70 mostra o limite: a regra só vale se estiver escrita e o plano a respeitar |
| **Gates do CI** (lint, cobertura ≥ 70%, integração, sistema, ponta a ponta) | O ramo `teste/34-cobertura-abaixo` provou o limite; as falhas da #94 e da #96; o `tar` da #89 (só depois do merge) |
| **Provas na metro-dev antes do merge** (migrações, blue-green, falhas, carga) | #76: checksums com CRLF. #77: mínimo de pedidos. #106: portas antigas. #117: 0 bilhetes em dev. #109: passou 4/4 |
| **Revisão por outro membro** | A #37 (PR 41) foi revista (4.3), mas a revisão dos PRs não registou defeitos: foram apanhados por quem supervisionava o agente (ver 8.8) |
| **Ruleset da `main`** | Não exige a pipeline verde (3.1); na #95 foi preciso consultá-lo para corrigir o relatório. Não há registo de merges bloqueados |
| **Teste manual** | #88 e #94: menu "Conta" com botões mortos; #86: `criar-validador.sh` |

Nenhum controlo teria apanhado tudo. O que está **fora do código** (planos, condições, IPs, afirmações) escapou à pipeline e só a revisão humana o apanhou.

## 8.7 Tarefas representativas

Sem duração nem número de prompts (8.1).

**#76 Migrações versionadas (PR 80; média; 2 defeitos de revisão).** O agente escreveu o `migrar.sh` e o `testar.sh`; o fluxo ficou no `deploy.sh` e no `arrancar.sh`. *Humano:* recusou o 1.º plano, e a prova mostrou a falha dos checksums com CRLF. Voltou a fechar na ativação (PR 84 e 85).

**#106 HTTPS, plano B (PR 107; média; 4 defeitos).** O agente fez o `metro_https.conf`, o `arrancar.sh` mais estrito e o `urls-cliente-web.sh`. *Humano:* apanhou os quatro defeitos da 8.5. A tarefa com mais defeitos de revisão, e a que mais dependia de factos do ambiente que o agente não vê.

**#109 Testes de falha (PR 110; alta; sem defeitos).** O agente escreveu e correu o `testes-falha/testar.sh` na metro-dev: 4/4 à primeira, uma tarefa bem delimitada, com critério verificável.

**#117 Prova de carga (PR 118; média; 3 defeitos).** O agente escreveu o `carga.js` (k6) para o RNF-07 e o RNF-08. *Humano:* a verificação pedida apanhou os três defeitos. Corrigido, o RNF-07 falhou por 19 ms, registado como resultado da prova, não como defeito.

## 8.8 Conclusões e o que faríamos diferente

- O agente foi **muito eficaz em código com critério de aceitação verificável** (41 de 60 em autonomia alta) e **menos fiável onde depende de factos do ambiente** (IPs, portas, condições dadas) **e de afirmações sobre o estado do mundo** (relatório). Aí, a revisão do plano foi o controlo mais barato e útil.
- A pipeline apanhou a mecânica, não a intenção. Os gates mais pesados correm só na `main`, e o único retrabalho veio daí.
- **Registar o `tarefas.csv` no fecho de cada PR**, automaticamente: foi a nossa maior falha de processo.
- **Medir o esforço:** horas de início e fim e número de prompts por tarefa desde o primeiro dia. Sem isso, não podemos dizer quanto tempo o agente poupou, só que a maior parte das tarefas correu sem retrabalho.
- **A revisão do colega funcionou mais como confirmação do que como deteção.** A discutir: uma lista de verificação, ou entrar mais cedo, no plano.
- Escrever no plano as **condições dadas** (IPs, o que não se altera, o ambiente do utilizador) como lista de verificação, porque a maioria dos defeitos de revisão foi plano a contrariá-las.
- Um segundo gate de ponta a ponta antes do merge, para que um erro como o do `tar` não chegue à `main`.

## 8.9 Limitações conhecidas de infraestrutura e operação

> As limitações que resultam de decisões de design (outbox, relay, `aud` do token) estão na secção 2.6.

Não se repetem as da 7.6 (HTTPS com autoridade própria, segredos sem environment protegido, rotação manual, cópias sem mecanismo periódico). O blue-green e as migrações automáticas estão ativos desde 02/12 (mitigações na 7.3).

| Limitação | Consequência | Fonte |
| --- | --- | --- |
| Passwords passadas aos contentores como variáveis de ambiente | Visíveis em `docker inspect` a quem está no grupo `docker` da metro-prod | `deploy/prod/README.md`, "Riscos aceites" |
| Consola de administração do Keycloak (`/auth/admin`) acessível pelo nginx | Hoje só a partir da rede do DEI; tem de ser restringida antes do IP público | idem |
| `admin` do Keycloak temporário | Falta um administrador definitivo com 2FA | `deploy/prod/README.md`, "Passwords" |
| IPs das VMs ainda não fixados pelo DEI | O IP da metro-dev já mudou uma vez (era `10.17.0.189`); o `KEYCLOAK_ISSUER` da metro-dev depende dele | `deploy/dev/README.md`; PR #50 |
| Antes de promover um Core com variáveis novas, é preciso um arranque com os SHAs em produção | Sem isso, o relay não arranca e os eventos ficam no outbox, sem o smoke test o detetar | PR #50, PR #54; `deploy/prod/README.md`, "Variáveis novas de um serviço" |
| O log de erros do nginx de produção regista o pedido completo, com a query string | Exceção conhecida à RNF-12; por isso as APIs nunca põem dados sensíveis na query string | `deploy/prod/README.md`, "Logs e diagnóstico" |
| Imagens públicas no GHCR | Confirmado: as 4 imagens (core, bilhetes, notificacoes, web) são públicas no GHCR. Qualquer pessoa pode descarregá-las e ver o código dos serviços, apesar de o repositório ser privado. As imagens não contêm segredos: entram em runtime pelo `.env` e pelos GitHub Secrets (RNF-10). Melhoria futura: torná-las privadas (a metro-dev e a produção já fazem login no GHCR) | Estado do pacote no GHCR, confirmado pelo Diogo |
| `%2F` nos IDs pelo nginx de produção | Registado na issue #58 (aberta). O que se verifica nos ficheiros: o `nginx.conf` da Web App usa o `$request_uri` para um ID com `%2F` continuar a ser um só segmento; o `rotas.conf` de produção usa `proxy_pass http://core/;` | `services/web/nginx.conf`; `deploy/prod/nginx/rotas.conf` |
