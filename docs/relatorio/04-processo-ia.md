# 4. Processo de desenvolvimento com IA e agentes

> Responsável: Tomás. **Esta parte e o anexo cobrem até 01/12** (PR #1 a #71); os números e as datas que se seguem são "à data de 01/12". A parte 8 cobre até 05/12. O enunciado pede: ferramentas e modelos usados, como os agentes foram configurados e que contexto receberam, que tipos de tarefas lhes foram delegadas, e como o uso dos agentes evoluiu ao longo do projeto.

Até ao planeamento da entrega final, a equipa usou o Claude Opus 5.5 no claude.ai; a partir de 26/11, o Claude Code, uma tarefa por issue, branch e PR. O contexto veio do `CLAUDE.md`, das issues e das memórias do agente. O controlo humano foi a revisão do plano, a aprovação de cada edição, os testes manuais e a aprovação de cada PR por outro membro. 158 dos 162 commits dos 35 PRs fundidos têm o trailer do Claude.

## 4.1 Ferramentas e modelos

| Fase | Ferramenta e modelo | Para quê | Fonte |
| --- | --- | --- | --- |
| M1 (outubro) | Claude Opus 5.5, claude.ai | Enunciado, requisitos e ambiguidades, proposta de arquitetura | `prompts/prompts.md` |
| M2 (04 e 05/11) | Claude Opus 5.5, claude.ai, numa só conversa | Core e Bilhetes, testes, Dockerfile, compose, workflows, deploy | Registo da M2 (`778284c`) |
| Planeamento da entrega final (17, 19 e 26/11) | Claude Opus 5.5, claude.ai, na mesma conversa | Plano, tarefas por pessoa, pedido das VMs, `CLAUDE.md`, modelos de issue e de PR | Registo do planeamento (`24d4f6c`) |
| Entrega final, a partir de 26/11 | Claude Code 2.1.332, Opus 5.5 (Sonnet 5.5 a partir de 03/12), conta Claude Pro | Implementação das issues, em plan mode e com aprovação manual | `prompts/prompts-m3.md`; corpo dos PRs (anexo) |

A escolha do Claude Code foi do grupo. A diferença está no acesso ao repositório: no claude.ai, o contexto (zip do repositório, enunciado, output do terminal) era copiado à mão; o Claude Code lê os ficheiros, propõe um plano, edita e corre comandos. O registo do planeamento saiu do `prompts/prompts-m3.md` na tarefa #137; o ficheiro atual tem os prompts das sessões do Claude Code.

**Permissões.** Plan mode e depois aprovação manual de cada edição e comando. O modo automático só esteve ligado uma vez, por engano e sem edições (4.6, n.º 4). Ficheiros fora da pasta do projeto: sempre recusados. A configuração das permissões não está no repositório.

**Modelo.** O agente correu no portátil. Opus 5.5 de 27/11 a 01/12; a partir de 03/12, Sonnet 5.5 a implementar e Opus em plan mode nas tarefas de maior risco (#76, #77, #106, #109). Planos em `.planos/NN.md`, fora do Git; `/clear` entre tarefas.

Fontes: `git show 24d4f6c:prompts/prompts-m3.md` (P-03, sessão 4) e `git log --all`.

## 4.2 Configuração e contexto dos agentes

### 4.2.1 O `CLAUDE.md`

O `CLAUDE.md`, na raiz do repositório, é lido pelo Claude Code no início de cada sessão. A primeira versão foi feita no planeamento no claude.ai e entrou no repositório a 19/11, com 83 linhas e 7 secções (O projeto, Arquitetura, Stack, Comandos, Convenções, Regras que o agente nunca pode quebrar, Quando uma tarefa está feita). A última obriga a atualizá-lo quando muda uma decisão de arquitetura; por isso, 23 das 24 alterações na `main` entraram pelo PR da própria funcionalidade.

| Data | PR | Linhas | O que entrou |
| --- | --- | --- | --- |
| 19/11 | sem PR | 83 | Versão inicial |
| 27/11 | #7 | 84 | A pipeline corre na VM `metro-dev` |
| 28/11 | #31, #33, #38 | 86 | Papel `administrador`; Web App; cobertura mínima de 70% |
| 28/11 | #39 | 114 | Secção "Logs e ID de correlação" |
| 28/11 | #40 | 122 | Secção "Produção" |
| 29/11 | #41, #42, #44 | 129 | Promoção; convenção de eventos; RabbitMQ no deploy |
| 30/11 | #50 | 155 | Secção "Autenticação e autorização" |
| 30/11 | #51, #53, #54 | 177 | Vigência; integração do Core; "Eventos e outbox" |
| 30/11 | #56, #62 a #67 | 216 | Web App; cópias iguais; tipos, compra, estado e consulta dos bilhetes; outbox partilhado |
| 01/12 | #68, #69, #71 | 219 | Login, bilhetes, tema e menu da Web App |

Em palavras, passou de 632 para 4536. O conteúdo passou de regras gerais a decisões que o agente tem de respeitar nas tarefas seguintes, com o ficheiro e a função onde estão (por exemplo, as cópias iguais nos três serviços, depois verificadas pela pipeline, PR #62).

Fonte: `git log --format=%h -- CLAUDE.md` e `git show <commit>:CLAUDE.md | wc -l`.

### 4.2.2 Modelos de issue e de pull request

O modelo de issue tem duas secções para o agente: "Fora do âmbito" (para o agente não se espalhar) e "Notas para o agente" (ficheiros, decisões já tomadas, armadilhas). O modelo de PR pede "Como foi feito", uma lista de verificação (testes, pipeline, segredos, `tarefas.csv`, prompts) e o que o revisor deve olhar com atenção. Só os 11 primeiros PRs (#1 a #39) preencheram "Como foi feito"; os seguintes descrevem o que muda e a verificação (anexo).

Fonte: `.github/ISSUE_TEMPLATE/tarefa.md` e `.github/pull_request_template.md`.

### 4.2.3 Memórias do Claude Code

O Claude Code guarda regras na sua memória, no portátil, e lê-as no início de cada sessão. Foram guardadas 15 entre 27/11 e 01/12, cada uma depois de uma correção humana, com a issue de origem e o motivo: por exemplo, editar com a ferramenta de edição para o humano ver o diff (#8), nunca passar credenciais pela sessão (#22), `docker compose` só num projeto de teste (#16). Como são locais, não passam para os outros membros nem se anexam; as que valem para todos estão também no `CLAUDE.md`. A 4.6 liga cada incidente à regra que originou.

### 4.2.4 Prompts

O prompt da primeira tarefa (issue #2, 26/11) começava assim:

> Lê o CLAUDE.md. Tarefa: issue #2 — acrescentar o RabbitMQ e o Keycloak ao ambiente de dev em deploy/dev/docker-compose.yml. *[seguido dos requisitos, das restrições e da verificação, conforme a issue #2]*

É o padrão de todas as tarefas: ler o `CLAUDE.md` e seguir a issue. Os prompts seguintes foram preparados no claude.ai, que também reviu os planos do Claude Code e guiou os passos manuais (VPN, metro-dev, produção). Cada um termina com um bloco "Poupança" (o que ler, que testes correr, resumo em N linhas, commit local), porque as primeiras tarefas gastavam muitos tokens.

**O registo manual parou aqui.** Os prompts e o `metricas/tarefas.csv` não tiveram nada depois da issue #2. No fim (tarefa #137), os prompts de todas as sessões foram recuperados dos registos locais, sem segredos, para o `prompts/prompts-m3.md`; o `tarefas.csv` foi reconstruído a 05/12 (8.1). A duração de cada tarefa não foi medida (8.8).

Fonte: `prompts/prompts-m3.md`, sessão 1.

## 4.3 Tarefas delegadas e supervisão humana

### 4.3.1 Seis tarefas em detalhe

Seis issues, duas de cada membro, uma de cada área, só com dados do corpo do PR, dos commits e das reviews.

| Issue / PR | Membro, área | O que o agente fez | O que os humanos fizeram | Revisor | Commits (trailer) |
| --- | --- | --- | --- | --- | --- |
| #2 / PR #3 | Diogo, infraestrutura | RabbitMQ e Keycloak no dev, versões fixas, `${VAR:-}` | Teste manual: RabbitMQ healthy, login nas consolas, fila persiste, Core e Bilhetes a responder | bernardoesperanca | 0/1 |
| #37 / PR #41 | Diogo, produção | `promover-prod.yml`, `autorizar-prod.yml`, `promover.sh` com smoke test e rollback | Prova na metro-prod: rollback de uma falha simulada, duas promoções, SHA sem run recusado | tomascn24-hue | 6/6 |
| #16 / PR #54 | Bernardo, Core | Outbox do `PerturbacaoAlterada`; relay com publisher confirms e `SKIP LOCKED` | Não registado no PR; incidente na verificação local (4.6, n.º 7) | Fandango29 | 6/6 |
| #55 / PR #56 | Bernardo, Web App | Páginas públicas, cliente da API, proxy sem CORS | Teste ponta a ponta com contentores descartáveis | Fandango29 | 7/7 |
| #22 / PR #31 | Tomás, identidade | Realm do Keycloak, import no arranque, script dos utilizadores | Realm escrito à mão (a exportação inclui chaves privadas); proposta de passwords na sessão recusada; verificação com credenciais fora da sessão | Fandango29 | 3/3 |
| #26 / PR #64 | Tomás, Bilhetes | `POST /bilhetes` com `Idempotency-Key`, `ON CONFLICT`, `FOR SHARE` | Prova de falha: sem o `ON CONFLICT` falham 3 testes, sem o `FOR SHARE` 2 | Fandango29 | 5/5 |

As outras 29 tarefas estão no [`anexo-tarefas-delegadas.md`](anexo-tarefas-delegadas.md), uma linha por PR, com o mesmo critério.

### 4.3.2 Que tipos de tarefas foram delegados

Todas as áreas tiveram tarefas feitas com o agente: infraestrutura de dev e produção, modelo de dados, endpoints do Core e do Bilhetes, segurança, eventos, testes de integração, pipeline, observabilidade, Web App e o próprio relatório. Só dois PRs foram feitos à mão: o registo dos prompts (PR #1) e a estrutura do relatório (PR #5). As decisões ficaram com os humanos, no plano: por exemplo, o preço do passe mensal (PR #30), o realm escrito à mão (PR #31) e a convenção de eventos (PR #42). Ver o anexo.

### 4.3.3 Commits feitos com o agente

Commits com o trailer `Co-Authored-By: Claude Opus 5.5`, por autor e por semana ISO, em todas as refs, sem os 35 commits de merge e squash feitos pelo GitHub:

| Autor | Semana de 23 a 29/11 | Semana de 30/11 a 06/12 (contada até 01/12) | Total |
| --- | --- | --- | --- |
| Bernardo | 14 de 14 | 47 de 48 | 61 de 62 |
| Diogo | 32 de 36 | 5 de 5 | 37 de 41 |
| Tomás | 13 de 13 | 47 de 47 | 60 de 60 |

Os commits do Diogo sem o trailer das semanas 43 a 47 (39) são anteriores ao Claude Code. O trailer mostra que o agente participou, não quanto escreveu.

Fonte: `git log --all -i --grep='Co-Authored-By: Claude' --format='%cn|%an|%ad' --date=format:'%G-W%V'`.

## 4.4 Como o trabalho do agente foi verificado

Nenhum resultado do agente foi aceite só porque o agente o dava como certo. A estratégia de testes está na parte 5 e os gates da pipeline na parte 6; aqui fica o que é próprio do trabalho com o agente.

- **Revisão do plano antes da execução.** Sete PRs registam correções ao plano ou propostas recusadas (anexo). No PR #30, por exemplo, o plano foi corrigido antes de ser executado: chave de idempotência por passageiro, preço pago no bilhete e um CHECK que não deixa passar NULL.
- **Prova de que os testes podem falhar.** O código era partido de propósito e os testes tinham de falhar, sendo depois reposto (PR #53 e PR #63 a #67).
- **Medir antes de confiar num número.** No PR #38, o agente descobriu que o Vitest só contava os ficheiros importados: a Web App aparecia com 100% e tinha 50%. A medição passou a incluir todo o `src/`, sem baixar o limite.
- **Testes manuais pelos humanos.** Os passos com credenciais e browser foram feitos pelos membros, fora da sessão (PR #31, #68, #69).
- **Verificação automática do `CLAUDE.md`.** As cópias partilhadas são comparadas pela pipeline (PR #62).
- **Aprovação cruzada.** Cada PR precisa de 1 aprovação de outro membro, e os 35 têm-na; nenhum tem comentários de revisão, por isso não há registo do que cada revisor viu. A 8.8 conclui que a revisão funcionou mais como confirmação do que como deteção de defeitos.

Fonte: corpo dos PRs e `gh pr view <n> --json comments,reviews`.

## 4.5 Segurança no trabalho com agentes

O agente trabalhou com acesso ao repositório, aos contentores locais e ao terminal, por isso as regras ficaram escritas antes da primeira tarefa, na secção "Regras que o agente nunca pode quebrar" do `CLAUDE.md`:

1. Nunca escrever passwords, tokens ou chaves em ficheiros do repositório.
2. Nunca editar ou ler ficheiros `.env`.
3. Nunca reescrever o histórico.
4. Nunca fazer push diretamente para a `main`.
5. Nunca apagar ou desativar testes para fazer a pipeline passar.
6. Não acrescentar funcionalidades que a tarefa não pede.

As regras 3 e 4 também são impostas pelo GitHub (proteções da `main` desde a M2 e PRs com uma aprovação na entrega final).

Outras regras vieram das correções durante o trabalho (4.2.3 e 4.6):

- **Credenciais fora da sessão:** passwords só num terminal à parte, com `read -s`; o `.env` nunca é tocado.
- **Sem push nem PR pelo agente:** só commits locais.
- **Os testes nunca mexem no ambiente de dev:** projeto de teste próprio, etiqueta `metro.testes`, esquema só apagado numa base `metro_testes`.
- **Nada sensível nos logs:** nem tokens, nem cabeçalhos, nem códigos de bilhete (`CLAUDE.md`, "Logs e ID de correlação").

As provas pesadas (migrações, blue-green, falhas, carga) foram corridas pelo humano na metro-dev (parte 7).

## 4.6 Incidentes e o que mudou

Só os incidentes com evidência no repositório ou nas memórias do Claude Code (4.2.3). "Origem" diz quem propôs ou fez o que correu mal, quando a fonte o diz. Nenhum chegou à produção, exceto o n.º 13.

| N.º | Issue | O que aconteceu | Origem | Impacto | Correção e regra nova | Fonte |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | #6 | O plano previa testar o `deploy.sh` com o `.env` fora do caminho | Claude Code (plano) | Nenhum: recusado | Regra 2 aplicada; valores fictícios | PR #7 |
| 2 | #8 | Ficheiros alterados por comandos de shell (`cat >>`, heredocs), sem diff para o humano | Claude Code | O humano aprovava sem ver a alteração | Só a ferramenta de edição | Memórias |
| 3 | #8 | `CHECK` do `atraso_min` que deixava passar NULL; um teste que passava quando devia falhar | Claude Code (o `CHECK`) | Nenhum: apanhado antes do merge | `CHECK` com igualdade de booleanos, pedido também no PR #30 | PR #18; PR #30 |
| 4 | #19 | Auto mode ligado por engano no início da sessão | Não registado | Só comandos de leitura | Aprovação manual reposta | PR #20 |
| 5 | #22 | Plano com as passwords do Keycloak dentro da sessão | Claude Code (plano) | Nenhum: recusado | Credenciais fora da sessão, com `read -s` | PR #31; memórias |
| 6 | #23 | Teste de largura que com o jsdom passaria sempre; imagens sem versão exata; lockfile no portátil | Claude Code (plano) | Nenhum: corrigido no plano | Testes que podem falhar; versões com `docker manifest inspect`; lockfile num contentor | PR #33; memórias |
| 7 | #16 | `docker compose up -d --build core core-db` no projeto de dev, sem `-p` nem ambiente falso | Claude Code | Recriou o Core e o `core-db` locais com o `.env` real | Compose só num projeto de teste; perguntar antes de tocar no ambiente local | Memórias |
| 8 | #24 | Números de requisitos errados no plano, por ler a especificação com `pdftotext -layout` | Claude Code | Corrigido no plano | `pdftotext -raw`; perguntar se a especificação e a issue divergem | Memórias |
| 9 | #25 | A RNF-10 citada para mensagens de erro e logs, que não cobre | Não registado | Rastreabilidade errada num comentário e num teste | Regra escrita sem ID de requisito | `b02331c` |
| 10 | #59 | Contagens diferentes dos testes do relay a mover (23 e 19) | Claude Code | Risco de um teste desaparecer | Tabela antigo → novo e totais do `--collect-only` (632 → 633) | Memórias; PR #67 |
| 11 | #27 | Somar horas de relógio dava 23 ou 25 horas ao passe diário na mudança de hora | Não registado | Nenhum: os testes apanharam-no | Contas em UTC; 4 testes falham sem isso | PR #65 |
| 12 | — | O IP da metro-dev mudou depois de um reinício | Ambiente (VM do DEI) | Documentação, realm de dev e `KEYCLOAK_ISSUER` com o IP antigo | IP atualizado e aviso | 8.9; PR #44; PR #50 |
| 13 | #37 | Logs de acesso duplicados no nginx de produção, um deles com a query string | Não registado | Query string nos logs de produção entre 28 e 29/11 (RNF-12) | `access_log` dentro de cada `server` | `3897ff1`; PR #41 |
| 14 | — | `partialImport` com `OVERWRITE` tira os papéis a todos os utilizadores; sugerido no claude.ai | claude.ai | Testado no Keycloak 26.4.7; em produção tirava o acesso aos passageiros | Nunca `OVERWRITE`; só `SKIP` | `deploy/prod/README.md`; `CLAUDE.md` |

Os n.º 8 e 9 são do mesmo tipo: associar um requisito a algo que ele não cobre; a correção foi voltar à especificação. Antes do Claude Code, o registo da M2 já tinha 12 erros, 7 com origem no claude.ai (resumo do registo da M2, `778284c`).

## 4.7 Evolução do uso dos agentes ao longo do projeto

O uso da IA passou de uma conversa, com o contexto copiado à mão, para um agente dentro do repositório, com o contexto escrito e cada vez mais regras; as tarefas passaram de um serviço para dois ou três ao mesmo tempo.

| Período | Como a IA foi usada | Evidência |
| --- | --- | --- |
| M1 (outubro) | Conversa no claude.ai com o enunciado | `prompts/prompts.md` |
| M2 (04 e 05/11) | A mesma conversa, com o repositório em zip; a equipa copiava o código. 58 prompts e 12 erros | Registo da M2 |
| 17 e 19/11 | Planeamento; `CLAUDE.md`, modelos de issue e de PR | Registo do planeamento |
| 26/11 | Primeira tarefa com o Claude Code (#2) | PR #3 |
| 27/11 a 01/12 | Uma issue por tarefa; 15 memórias e 23 alterações ao `CLAUDE.md` | 4.2 |
| 30/11 e 01/12 | Tarefas entre serviços (#24, #59) | PR #62; PR #67 |

- **Mais contexto escrito, menos correções repetidas:** memórias guardadas ao longo dos cinco dias (2, 1, 3, 6 e 3); as que foram pedidas de novo passaram a entrar no plano sem serem pedidas.
- **Prova de falha:** desde o PR #53 (30/11) em quase todas as tarefas (4.4).
- **Menos registo do processo:** só a primeira tarefa teve o prompt e o `tarefas.csv` (4.2.4).
- **Volume:** 59 commits com o trailer na semana de 23 a 29/11 e 99 na seguinte, até 01/12 (4.3.3).
- **Depois de 01/12:** Opus a planear e Sonnet a implementar, bloco "Poupança" e provas pesadas pelo humano na metro-dev (4.1, 4.2.4).

## 4.8 Reflexão

> Esta secção é a opinião da equipa. Os factos de apoio estão nas secções anteriores e na parte 8.

**O que correu bem.** O agente foi muito eficaz em código com critério de aceitação verificável (31 de 48 tarefas em autonomia alta, 8.8). O controlo mais útil foi a revisão do plano antes de o agente mexer em ficheiros, com a prova de falha dos testes (4.4).

**O que correu mal.** O agente foi menos fiável onde depende de factos do ambiente (IPs, portas, condições dadas), como na #106, a tarefa com mais defeitos de revisão (4 defeitos, 8.8). Do lado do processo, a maior falha foi o registo (4.2.4, 4.4).

**O que fariam diferente.** Registar o `tarefas.csv` automaticamente no fecho de cada PR e medir a duração e os prompts por tarefa desde o primeiro dia; escrever no plano as condições dadas (IPs, o que não se pode alterar) como lista de verificação; e dar à revisão do colega uma lista de verificação, ou fazê-la no plano (8.8).
