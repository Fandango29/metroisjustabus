# 8. Evidência, métricas e análise crítica

> Responsável: Diogo. O enunciado pede: esforço de desenvolvimento, autonomia dos agentes e intervenção humana, iterações e retrabalho, defeitos e falhas de validação, resultados dos testes e da CI/CD, tarefas representativas, e onde os agentes foram eficazes, onde falharam e que práticas e mecanismos de validação ajudaram a detetar ou prevenir problemas.

Os resultados dos testes estão na parte 5 e os números das execuções na 6.6; aqui analisa-se o processo.

## 8.1 Dados e método

Há duas fontes, em `metricas/`: `tarefas.csv` (uma linha por tarefa) e `pipeline.md` (gerado por `analisar.py` a partir do histórico de execuções do GitHub).

**Falha de processo, dita com franqueza:** o registo contínuo das tarefas falhou. Não se foi escrevendo no dia em que cada tarefa fechava. O `tarefas.csv` foi **reconstruído a 05/12/2026** a partir do plano de tarefas e do GitHub (issues, PRs e execuções). Consequências:

- Não há horas de início e de fim nem número de prompts por tarefa no `tarefas.csv`. Não se mede a duração das tarefas nem o esforço em horas; o esforço vê-se pelas iterações (PRs por tarefa) e pelo retrabalho, e o esforço de cada pessoa é descrito por ela na parte 9, com uma estimativa em horas feita por cada membro no fim do projeto.
- O registo dos prompts também não foi contínuo (parou na issue #2). No fim, os prompts de todas as sessões do Claude Code foram recuperados dos registos locais e estão em `prompts/prompts-m3.md`, por sessão, com a data e a hora (4.2.4). Mesmo assim, não se mediu o tempo que o agente poupou nem a duração e o esforço de cada tarefa, e os prompts não foram contados por tarefa.
- O retrabalho conta-se pelos PRs de correção que referem a issue (`Closes/Refs #N`). Pode haver retrabalho por contar, quando o PR de correção não referia a issue.
- Os defeitos apanhados por humanos (`defeitos_revisao`) vêm da memória de quem supervisionou, não de um registo da altura. A 8.5 lista-os um a um, para o leitor poder avaliar a contagem.
- Os dados da pipeline guardam só as últimas execuções e só o resultado global de cada uma, não os jobs.

**Regra fixa da autonomia** (aplicada a cada tarefa com PR): **alta** = sem falhas de pipeline, sem defeitos de revisão e sem retrabalho; **média** = falhas ou defeitos corrigidos no próprio PR; **baixa** = precisou de retrabalho num PR posterior. A regra é mecânica e severa: um único defeito de revisão tira a tarefa da "alta".

**Atribuição das falhas:** uma falha num ramo conta à tarefa do PR desse ramo. Uma falha na `main` conta à tarefa do último PR integrado nos 30 minutos anteriores (critério mecânico, que pode atribuir mal). Sem PR nesse intervalo fica por atribuir (a falha de `Promover para produção` de 02/12 e as de 05/11). O ramo `teste/34-cobertura-abaixo` falhou de propósito, para provar o limite de cobertura, e não conta.

**Limites:** 66 linhas (issues e PRs até 07/12/2026), das quais 60 têm PR (as outras são trabalho manual nas VMs, criação de issues, a #60 fechada sem PR e a #145, em curso). "Responsável" é o autor do PR, que supervisionou o agente. O agente é sempre o Claude Code, por isso **não há comparação entre agentes nem entre modelos**. A coluna `iteracoes` conta PRs, não rondas de conversa.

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

Leitura, com cuidado: a S3 tem mais tarefas médias porque concentra o trabalho de maior risco (migrações, blue-green, HTTPS, notificações, validação). A diferença entre membros reflete também o tipo de tarefa: o Diogo ficou com a infraestrutura, onde o agente mais precisou de correção (17 dos 22 defeitos de revisão estão em tarefas dele; ver a tabela da 8.5). Com tão poucas tarefas por pessoa, não se tiram conclusões sobre as pessoas.

**Defeitos de revisão vs. defeitos de pipeline.** O total é de **22 defeitos de revisão** (apanhados por humanos, em 14 tarefas) e **8 defeitos de pipeline** (execuções falhadas no ramo antes do merge, ou na `main` atribuídas à tarefa, em 6 tarefas).

| Membro | Defeitos de revisão | Defeitos de pipeline |
| --- | --- | --- |
| Diogo Santos | 17 | 3 |
| Bernardo Esperança | 3 | 5 |
| Tomás Neto | 2 | 0 |

![Figura 8.2 — Defeitos da pipeline e da revisão por responsável](figuras/tarefas-defeitos-por-pessoa.png)

*Figura 8.2 — Defeitos apanhados pela pipeline e na revisão humana, por responsável da tarefa.*

O padrão que se vê é que **a pipeline e os humanos apanham coisas diferentes**. Os defeitos humanos (17 no Diogo) são sobretudo de **plano e de condições dadas**, anteriores a qualquer teste: um plano que contraria uma restrição, um IP antigo, uma afirmação sem prova. Os da pipeline (5 no Bernardo) são de **mecânica de teste**: listas fixas desatualizadas, uma corrida na contagem do RabbitMQ, um input em falta num workflow. Uma pipeline não apanha um plano errado, e uma revisão humana não apanha uma corrida intermitente.

**Retrabalho:** uma só tarefa precisou de um PR de correção depois do merge (#89, PR 108), a única de autonomia baixa. Pode haver retrabalho por contar (ver 8.1).

## 8.3 Pipeline

Dados de `metricas/pipeline.md` (330 execuções, de 04/11 a 07/12/2026; o histórico de execuções, `runs.json`, foi descarregado a 07/12). Depois de 05/12 houve **18 execuções, todas com sucesso** (nenhuma falha nova a classificar), todas a 07/12: 8 de CI/CD da #135 (4 no ramo `feat/135-metricas-final` e 4 na `main` depois do merge do PR 136), 8 de CI/CD da #139 (4 no ramo `feat/139-monitorizacao-prod` e 4 na `main` depois do merge do PR 140) e 2 do workflow novo `Monitorização da produção` (`observabilidade-prod.yml`), a ativação da monitorização em produção (runs 47815544241 e 47816786172; ver 7.5). Os PRs da #137, da #141 e da #143 só mudaram documentação e não fizeram correr nenhum workflow.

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

- **Falhas por semana** (semana de calendário, com a segunda-feira indicada): 2 em 10 execuções (semana de 02/11), 0 em 1 (16/11), 4 em 80 (23/11), 6 em 221 (semana de 30/11 a 06/12) e 0 em 18 (semana de 07/12). A taxa desce de 20% para 2,7% à medida que o volume sobe, e na última semana não houve falhas.
- **Deploys em dev:** 152 execuções `CI/CD*` na `main` por `push`, 150 com sucesso e 2 com falha (falha em qualquer job, não só no deploy).
- **Falhas depois de 02/12 (id, data, workflow).** Os números da 6.6 são de 02/12 (203 execuções, 6 falhas, todas provocadas). Depois de 02/12 houve **5 falhas**, todas reais (nenhuma foi pedida): 47145164058 (03/12, CI/CD Core, ramo `feat/93-lotacao`); 47154345436 e 47155907362 (03/12, CI/CD Notificações, ramo `feat/96-envio-notificacoes`); 47357145410 (04/12, CI/CD Core, ramo `feat/94-web-bernardo`); 47366546133 (04/12, CI/CD Web App, **na `main`**, o `tar` da #89, corrigido no PR 108). Fonte: `metricas/dados/runs.json`. Depois de 05/12 não houve falhas.
- **Provadas de propósito vs. reais.** Das 12 falhas, 7 foram provas pedidas (as 2 de 05/11, o smoke test simulado do Core a 27/11, o ramo `teste/34-cobertura-abaixo` a 28/11 e as 3 promoções de 29/11 e 02/12, abaixo) e 5 foram falhas reais, todas depois de 02/12 e todas apanhadas pela pipeline (quatro em ramos, antes do merge; a do `tar` já na `main`).
- **Produção:** 13 promoções com sucesso e 3 com falha (16 runs `Promover para produção`), 4 arranques e 1 rollback manual. As 3 falhas de promoção são de 29/11 (duas) e 02/12 (uma) e foram todas provas pedidas, nenhuma falha real: a 29/11 (run 46257175517) a demonstração do rollback com `simular_falha=true` (#37); a 29/11 (run 46257505243) a prova do gate de validação, com um SHA falso (`1111…`) recusado por não ter run verde da pipeline na `main`; e a 02/12 (run 46988695833) a demonstração do RNF-16 no blue-green (falha simulada e rollback automático).
- **O `historico-promocoes.jsonl` da VM** (retrato de 05/12) tem **16 registos**, e dois campos que se contam à parte e não se somam:
  - `resultado`: 14 `sucesso` e 2 `rollback` (16 registos). Os 2 `rollback` são os rollbacks automáticos provocados de propósito, um a 29/11 (antes do blue-green) e outro a 02/12 (demonstração do RNF-16);
  - `acao` (só nos registos depois da ativação do blue-green; os 3 de 29/11 não a têm): 12 `troca` e 1 `rollback_manual` (a demonstração do `rollback-prod.yml`, que tem `resultado` `sucesso`).

  **Em produção não houve nenhuma promoção falhada por erro real; todas as falhas foram demonstrações dos mecanismos de recuperação.**
- **Duração:** a incluir a espera por um runner. Os CI/CD dos serviços têm mediana de 3,4 a 3,8 min e p90 de 8,7 a 9,3 min (as execuções na `main` incluem os testes de sistema e o deploy).

A taxa de falha de 3,6% é baixa, mas **não mede a qualidade do código do agente**: a maior parte das correções aconteceu antes de a pipeline correr (no plano, na revisão, na verificação local), e os testes de ponta a ponta e de sistema só correm na `main`, depois do merge (o caso da #89 mostra-o). Mais números na 6.6.

## 8.4 Onde o agente foi eficaz

- **#109 (testes de falha)** passou à primeira (4/4 OK, prova reprodutível na metro-dev) e **#113 (pesquisa por nome e histórico)** também. Na #113 o erro local que apareceu era a base de dados do portátil desatualizada, não do agente.
- **#115 (testes do RF-63 e do RF-64):** o agente **parou sozinho** ao detetar que o RF-19 estava só parcial, em vez de escrever testes que passassem por cima da lacuna. É o comportamento que o `CLAUDE.md` pede ("testes honestos") e que mais custa a obter de um agente.
- **#2 (RabbitMQ e Keycloak no compose):** confirmou as versões das imagens antes de as usar, evitou imprimir segredos e avisou que o Keycloak em `start-dev` não guarda dados.
- **Provas reprodutíveis na metro-dev** (migrações, blue-green, falhas, carga): o agente escreveu os scripts de prova (`testar.sh`, `testar-ativacao.sh`, `testes-falha`, k6) que qualquer membro pode voltar a correr. Em tarefas de código em série (as 5 issues do Core nos PRs 45 a 49, as 4 do Bilhetes nos PRs 64 a 67) a autonomia foi alta.
- **#139 (monitorização em produção, Prometheus e Grafana)** passou à primeira: a prova (`deploy/prod/testes-observabilidade/testar.sh`) deu OK 8/8, e a ativação em produção correu com sucesso (runs 47815544241 e 47816786172).
- No conjunto, **41 de 60** tarefas com PR ficaram em autonomia alta. O tempo poupado não foi medido (ver 8.1).

## 8.5 Onde falhou ou precisou de intervenção

Os mesmos tipos de falha repetem-se:

1. **Planos que contrariavam condições dadas.** O 1.º plano da #76 voltava a correr scripts "idempotentes" sobre dados de dev (mudou para linha de base por deteção do efeito no esquema). O plano da #77 alterava o `promover.sh` contra a condição dada. O da #70 não dizia que o agente não pode arrancar o ambiente do utilizador. O da #72 omitiu um ajuste pedido.
2. **Afirmações sem prova.** Na #82 o texto afirmava um erro 500 em produção sem prova (removido). Na #95 afirmava que a pipeline bloqueia o merge sem verificar (corrigido depois de consultar o ruleset). Na #131 os códigos de erro das rotas novas vinham do `CLAUDE.md` e não do código (corrigido no mesmo PR).
3. **Testes e dados fixos que envelheceram.** Na #96 falharam listas e JSON fixos desatualizados nos testes, além de um input em falta no workflow das Notificações; a #94 e a #96 tiveram uma corrida na contagem do RabbitMQ.
4. **Referências desatualizadas.** Na #106 o plano usava o IP antigo da metro-prod (`.186`), a prova apontava a portas antigas, faltava o `NGINX_USER` e o `kcadm` devolvia atributos vazios.
5. **Forma errada de um dado.** Na #117 o `carga.js` tinha a forma da resposta errada, apanhado na verificação pedida; deu 0 bilhetes em dev e o ficheiro tinha as permissões erradas no contentor.
6. **Ferramenta não pedida.** Na #119 o agente tentou usar uma ferramenta MCP de artifacts sem motivo; a edição foi recusada.
7. **Retrabalho.** Na #89 falhou o `tar` no CI depois do merge, corrigido no PR 108.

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
| **Plan mode com revisão humana antes de implementar** | Os erros de plano da 8.5, apanhados antes de haver código: #76 (scripts a voltar a correr sobre dados de dev), #77 (alteração do `promover.sh` contra a condição dada), #70 (`rgba` literal que falharia o teste de CSS), #106 (IP antigo) |
| **Aprovação manual de cada edição** | #119: a ferramenta MCP de artifacts, sem motivo, foi recusada. Também permitiu rever cada diff (a regra de editar com `Edit`) |
| **Regras do `CLAUDE.md`** (segredos, nada de ler `.env`, sem Docker/compose no ambiente do utilizador) | #2: não imprimiu segredos; nas provas, a regra de só usar projetos de teste com `-p` e `--env-file` falso. A falha da #70 mostra o limite: a regra só vale se estiver escrita e o plano a respeitar |
| **Gates do CI** (lint, cobertura ≥ 70%, integração, sistema, ponta a ponta) | Cobertura: o ramo `teste/34-cobertura-abaixo` provou que a pipeline falha abaixo do limite. Integração e testes unitários: as falhas da #96 (listas fixas, input em falta) e da #94 e #96 (corrida do RabbitMQ). Ponta a ponta: o `tar` da #89 (mas só depois do merge) |
| **Provas na metro-dev antes do merge** (migrações, blue-green, falhas, carga) | #76: checksums com CRLF. #77: ajuste do mínimo de pedidos da prova. #106: prova a apontar a portas antigas. #117: 0 bilhetes em dev. #109: passou 4/4 |
| **Revisão por outro membro** | A #37 (PR 41) foi revista por outro membro (parte 4, 4.3). A revisão dos PRs por outro membro não registou defeitos. Os defeitos de revisão foram apanhados pelo membro que supervisionava o agente: na revisão do plano (plan mode), na aprovação de cada edição e nos testes manuais e provas na metro-dev (ver 8.8). |
| **Ruleset da `main`** | Na #95 foi preciso consultá-lo para corrigir a afirmação do relatório. O ruleset "Proteger main" (ativo) só deixa integrar por pull request com 1 aprovação de outro membro (o GitHub não deixa o autor aprovar o próprio PR), proíbe force push e impede apagar a `main`. Não exige a pipeline verde (regra da equipa, ver 3.1). Não há registo de merges bloqueados. |
| **Teste manual** | #88 e #94: menu "Conta" com botões mortos; #86: `criar-validador.sh` |

Os controlos são complementares: nenhum teria apanhado tudo. O que mais falhou à pipeline foi o que está **fora do código** (planos, condições, IPs, afirmações), e nesses casos só a revisão humana funcionou.

## 8.7 Tarefas representativas

Contagem do pedido ao merge, com o que o `tarefas.csv` e esta parte registam. A duração e o número de prompts não existem (8.1).

**#76 Migrações versionadas (PR 80; média; 2 defeitos de revisão).** O agente escreveu o `migrar.sh` (tabela de controlo, checksums, linha de base por deteção do efeito no esquema) e o `testar.sh` das migrações, e o fluxo ficou no `deploy.sh` e no `arrancar.sh`. *Humano:* recusou o 1.º plano (voltava a correr scripts "idempotentes" sobre dados de dev) e a prova mostrou que os checksums falhavam com CRLF. A #76 voltou a fechar na ativação (PR 84 e 85).

**#106 HTTPS em produção, plano B (PR 107; média; 4 defeitos).** O agente fez o `metro_https.conf`, o `arrancar.sh` mais estrito (recusa chave não 600, certificado em falta) e o `urls-cliente-web.sh`. *Humano:* apanhou o `NGINX_USER` em falta, o `kcadm` com atributos vazios, a prova a apontar a portas antigas e o IP antigo no plano. A tarefa com mais defeitos de revisão do projeto, e a que mais dependia de factos do ambiente que o agente não vê.

**#109 Testes de falha (PR 110; alta; sem defeitos).** O agente escreveu `deploy/dev/testes-falha/testar.sh` (RabbitMQ parado, Core e Notificações mortos a meio, entrega duplicada) e correu-o na metro-dev: 4/4. Passou à primeira, uma tarefa bem delimitada, com critério de aceitação verificável.

**#117 Prova de carga (PR 118; média; 3 defeitos).** O agente escreveu o `carga.js` (k6) para o RNF-07 e o RNF-08. *Humano:* na verificação pedida viu-se que o script lia a forma da resposta errada, que havia 0 bilhetes em dev e que as permissões do ficheiro no contentor estavam erradas. Depois de corrigido, o RNF-07 falhou por 19 ms: o resultado ficou registado como resultado da prova, não como defeito.

## 8.8 Conclusões e o que faríamos diferente

- O agente foi **muito eficaz em código com critério de aceitação verificável** (41 de 60 tarefas em autonomia alta) e **menos fiável onde depende de factos do ambiente** (IPs, portas, condições dadas) **e de afirmações sobre o estado do mundo** (relatório). Nesses casos a revisão do plano pelo humano foi o controlo mais barato e mais útil.
- A pipeline apanhou a mecânica (listas fixas, inputs, corridas), não a intenção. Os gates mais pesados (ponta a ponta, sistema) correm só na `main`, e o único retrabalho veio daí.
- **Registar o `tarefas.csv` no fecho de cada PR**, automaticamente (um passo do workflow ou um modelo de PR que o preenche a partir do ramo, das execuções e do corpo do PR), em vez de reconstruir no fim. Foi a nossa maior falha de processo.
- **Medir o esforço:** a duração, o número de prompts por tarefa e o tempo poupado não foram medidos (o registo contínuo falhou; os prompts das sessões do Claude Code só foram recuperados no fim, dos registos locais, para o `prompts/prompts-m3.md`). Faríamos diferente: registar horas de início e de fim e o número de prompts por tarefa desde o primeiro dia. Sem isso, não podemos dizer quanto tempo o agente poupou, só que a maior parte das tarefas correu sem retrabalho.
- **A revisão do colega funcionou mais como confirmação do que como deteção:** a revisão dos PRs por outro membro não registou defeitos, e os defeitos de revisão foram apanhados por quem supervisionava o agente (plano, aprovação de cada edição, testes manuais e provas na metro-dev). A discutir: a revisão do colega devia ter uma lista de verificação, ou entrar mais cedo, no plano.
- Escrever no plano as **condições dadas** (IPs, o que não se pode alterar, o ambiente do utilizador) como lista de verificação, porque a maioria dos defeitos de revisão foi plano a contrariá-las.
- Pôr um segundo gate de ponta a ponta antes do merge, para que um erro como o do `tar` da #89 não chegue à `main`.

## 8.9 Limitações conhecidas de infraestrutura e operação

> As limitações que resultam de decisões de design (outbox, relay, `aud` do token) estão na secção 2.6.

As limitações de infraestrutura e operação que estão na 7.6 não se repetem aqui: o HTTPS com certificado de uma autoridade própria (ativo desde 05/12), segredos de produção sem environment protegido, rotação manual das passwords e cópias de segurança sem mecanismo periódico. O blue-green e as migrações automáticas estão ativos em produção desde 02/12 (as mitigações estão na 7.3).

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
