# 4. Processo de desenvolvimento com IA e agentes

> Responsável: Tomás. **Esta parte e o anexo cobrem até 01/12** (PR #1 a #71); os números e as datas que se seguem são "à data de 01/12". A parte 8 cobre até 05/12. O enunciado pede: ferramentas e modelos usados, como os agentes foram configurados e que contexto receberam, que tipos de tarefas lhes foram delegadas, e como o uso dos agentes evoluiu ao longo do projeto.

Na M1, na M2 e no planeamento da entrega final, a equipa usou o Claude Opus 5.5 numa conversa no claude.ai. Na entrega final, a partir de 26/11, o código, os testes, a infraestrutura e a documentação foram feitos com o Claude Code, uma tarefa por issue, por branch e por pull request. O agente recebeu o contexto por três vias: o `CLAUDE.md`, que passou, à data de 01/12, de 83 para 219 linhas em 24 commits; as issues, escritas com um modelo próprio; e regras guardadas na memória do Claude Code depois de cada correção. Os PRs registam quatro pontos de controlo humano: o plano do agente, revisto e corrigido antes de ser executado; a aprovação manual de cada edição e de cada comando; os testes manuais, feitos fora da sessão do agente quando precisavam de credenciais; e a aprovação de cada pull request por outro membro. 158 dos 162 commits dos 35 pull requests fundidos têm o trailer `Co-Authored-By: Claude Opus 5.5`. Há duas falhas de registo: o registo manual dos prompts e o `metricas/tarefas.csv` pararam na issue #2 (os prompts de todas as sessões do Claude Code foram recuperados no fim, dos registos locais, para o `prompts/prompts-m3.md`), e as revisões dos PRs não deixaram comentários escritos.

## 4.1 Ferramentas e modelos

| Fase | Ferramenta e modelo | Para quê | Fonte |
| --- | --- | --- | --- |
| M1 (outubro) | Claude Opus 5.5, claude.ai | Tradução e explicação do enunciado, requisitos e ambiguidades em falta, divisão do enunciado, proposta de arquitetura | `prompts/prompts.md`, P-01 a P-07 |
| M2 (04 e 05/11) | Claude Opus 5.5, claude.ai, numa só conversa | Plano da M2, serviços Core e Bilhetes, testes, Dockerfile, compose, workflows, script de deploy | `git show 778284c:prompts/prompts-m2.md`, cabeçalho |
| Planeamento da entrega final (17, 19 e 26/11) | Claude Opus 5.5, claude.ai, na mesma conversa | Plano da entrega final, tarefas por pessoa, pedido das VMs, `CLAUDE.md`, modelos de issue e de PR, registo de métricas | `git show 24d4f6c:prompts/prompts-m3.md`, cabeçalho |
| Entrega final, a partir de 26/11 | Claude Code 2.1.332, Opus 5.5, conta Claude Pro | Implementação das issues, no repositório, em plan mode e depois com aprovação manual | `git show 24d4f6c:prompts/prompts-m3.md`, sessão 4; `prompts/prompts-m3.md` (prompts de todas as sessões); corpo dos PRs (anexo) |

A escolha do Claude Code foi uma decisão do grupo, tomada quando o assistente do claude.ai perguntou que agente usar antes de planear a entrega final ("Agente: Claude Code", `git show 24d4f6c:prompts/prompts-m3.md`, P-03).

O registo do planeamento no claude.ai (17, 19 e 26/11, P-01 a P-27) saiu do `prompts/prompts-m3.md` na tarefa #137 e fica no histórico do Git, no commit `24d4f6c` (`git show 24d4f6c:prompts/prompts-m3.md`). O ficheiro atual tem os prompts das sessões do Claude Code, por sessão e por data. Na mesma tarefa, o registo da M2 (`prompts/prompts-m2.md`) saiu do repositório e fica no commit `778284c` (`git show 778284c:prompts/prompts-m2.md`).

A diferença entre as duas ferramentas está no acesso ao repositório. No claude.ai, o contexto era copiado à mão para a conversa: "repositório do projeto (zip), enunciado, especificação da M1, resumos das aulas teóricas, e o output do terminal e da pipeline" (`git show 778284c:prompts/prompts-m2.md`, cabeçalho). O Claude Code trabalha dentro do repositório: lê os ficheiros, propõe um plano, edita e corre comandos, e cada edição e cada comando precisam de aprovação.

**Modo de permissões.** A primeira tarefa com o Claude Code (issue #2) foi feita "em plan mode e depois com aprovação manual de cada alteração" (`git show 24d4f6c:prompts/prompts-m3.md`, sessão 4). Os PRs que descrevem como foram feitos dizem o mesmo: "Plan mode com aprovação manual de cada edição e comando" (PR #18, PR #20) ou "Plan mode com aprovação manual" (PR #30, PR #31, PR #33, PR #38, PR #39). Há uma exceção registada: no PR #20, "o auto mode ficou ligado por engano no início da sessão: só correram comandos de leitura, e foi desligado antes de qualquer edição" (4.6). A configuração das permissões do Claude Code (o que é permitido sem perguntar e o que é recusado) não está no repositório.

**Versão e modelo.** O registo só tem a versão da sessão da issue #2 (Claude Code 2.1.332). O agente correu no portátil. O modelo de cada commit vê-se no trailer `Co-Authored-By` (`git log --all`): Opus 5.5 de 27/11 a 01/12 e, a partir de 03/12, Sonnet 5.5 a implementar, com o Opus em plan mode nas tarefas de maior risco (por exemplo, #76, #77, #106 e #109). Os planos ficam em `.planos/NN.md`, localmente (excluído pelo `.git/info/exclude`), e a sessão é limpa com `/clear` entre tarefas.

**Ficheiros fora da pasta do projeto.** Quando o agente pedia para ler ficheiros fora da pasta do projeto, só se aprovava caso a caso, dentro da pasta do projeto (opção "ask again next time"); fora dela, recusava-se.

**Modo automático.** Nunca foi usado, além do caso do PR #20, em que ficou ligado por engano e sem edições.

**Depois de 01/12.** O Opus passou a ser usado em plan mode nas tarefas de maior risco e o Sonnet a implementar (trailer a partir de 03/12). Os prompts passaram a terminar com um bloco "Poupança" (4.2.4) e as provas pesadas passaram a ser corridas pelo humano na metro-dev (4.7).

## 4.2 Configuração e contexto dos agentes

### 4.2.1 O `CLAUDE.md`

O `CLAUDE.md`, na raiz do repositório, é lido pelo Claude Code no início de cada sessão. A primeira versão foi feita na conversa de planeamento no claude.ai (`git show 24d4f6c:prompts/prompts-m3.md`, cabeçalho: "Artefactos produzidos com apoio da IA: … `CLAUDE.md`") e entrou no repositório no commit `354d1aa` (19/11), com os modelos de issue e de PR e o registo de métricas. Tinha 83 linhas e 7 secções: O projeto, Arquitetura, Stack, Comandos, Convenções, Regras que o agente nunca pode quebrar e Quando uma tarefa está feita.

A última secção obriga a manter o ficheiro: uma tarefa só está feita se, "se uma decisão de arquitetura mudou, este ficheiro foi atualizado" (`CLAUDE.md`, "Quando uma tarefa está feita"). Por isso, o ficheiro mudou dentro dos próprios PRs de cada funcionalidade: das 24 alterações na `main`, 23 entraram por um PR, junto com o código que descrevem.

| Data | Commit (PR) | Linhas | O que entrou |
| --- | --- | --- | --- |
| 19/11 | `354d1aa` (sem PR) | 83 | Versão inicial |
| 27/11 | `6e0a328` (PR #7) | 84 | A pipeline corre na VM `metro-dev` |
| 28/11 | `7464c97` (PR #31), `c275c37` (PR #33), `00b1b04` (PR #38) | 86 | Papel `administrador`; a Web App; a cobertura mínima de 70% (RNF-18) |
| 28/11 | `213bc02` (PR #39) | 114 | Secção "Logs e ID de correlação (RNF-12)": como escrever um log e o que nunca se regista |
| 28/11 | `7180332` (PR #40) | 122 | Secção "Produção" |
| 29/11 | `65b6d7f` (PR #41), `6534881` (PR #42), `6e3ad91` (PR #44) | 129 | Promoção para produção; convenção de eventos; RabbitMQ no deploy do dev |
| 30/11 | `c68c91a` (PR #50) | 155 | Secção "Autenticação e autorização (RNF-09)", com o exemplo de um endpoint protegido |
| 30/11 | `90831aa` (PR #51), `d8179c4` (PR #53), `e8f99e6` (PR #54) | 177 | Regra única de vigência; testes de integração do Core; secção "Eventos e outbox" |
| 30/11 | `2515472` (PR #56), `4c91db5` (PR #62), `bbe5cf5` (PR #63), `2316907` (PR #64), `bfd2f8e` (PR #65), `1e40a50` (PR #66), `939ddec` (PR #67) | 216 | Web App; cópias iguais nos três serviços; tipos de bilhete, compra, estado e consulta dos bilhetes; outbox partilhado pelo Core e pelo Bilhetes |
| 01/12 | `31ec33e` (PR #68), `55aaf31` (PR #69), `47dbf31` (PR #71) | 219 | Login, bilhetes, tema e menu da Web App |

Fonte: `git log --format=%h -- CLAUDE.md` e `git show <commit>:CLAUDE.md | wc -l`. Em palavras, o ficheiro passou de 632 para 4536. As linhas cresceram menos do que o conteúdo, porque as entradas novas são parágrafos longos numa só linha.

O conteúdo mudou de natureza. A versão inicial descrevia o projeto e dava regras gerais. As entradas novas registam decisões que o agente tem de respeitar nas tarefas seguintes, com o ficheiro e a função onde estão. Exemplos: "O estado é sempre **calculado** por `bilhetes.calcular_estado(bilhete, instante)` […] A coluna `estado` só recebe `emitido` na compra e **não é lida**" (secção "Autenticação e autorização", #27); "Nunca usar `partialImport` com `OVERWRITE`" (secção "Produção"); "Cópias iguais nos três serviços […] Quem alterar um destes ficheiros altera os três ao mesmo tempo" (#24).

Esta última regra deixou de depender só do agente a ler o `CLAUDE.md`. O `scripts/verificar-copias.sh` (commit `0c2ac05`, PR #62) compara as cópias e corre no início do job de testes do `servico.yml`: uma cópia diferente faz falhar a pipeline. No PR #39, a mesma regra era um "risco aceite", com a verificação manual (`sha256sum`).

### 4.2.2 Modelos de issue e de pull request

Os dois modelos entraram no mesmo commit do `CLAUDE.md` (`354d1aa`). O modelo de issue (`.github/ISSUE_TEMPLATE/tarefa.md`) tem duas secções pensadas para o agente: "Fora do âmbito" ("O que esta tarefa NÃO deve fazer, para o agente não se espalhar") e "Notas para o agente" ("Ficheiros relevantes, decisões já tomadas, armadilhas conhecidas"). O modelo de PR (`.github/pull_request_template.md`) pede "Como foi feito" (com o agente ou à mão), uma lista de verificação (testes novos, pipeline verde, nenhum segredo, linha no `tarefas.csv`, prompts registados) e "O que o revisor deve olhar com atenção" ("Partes geradas pelo agente de que não temos a certeza").

O modelo de PR só foi seguido nos primeiros PRs: 11 dos 35 PRs fundidos têm a secção "Como foi feito": os 11 primeiros, do PR #1 ao PR #39. Os seguintes descrevem o que muda e a verificação, mas não dizem como o agente foi usado (anexo).

### 4.2.3 Memórias do Claude Code

Além do `CLAUDE.md`, o Claude Code guarda regras na sua memória, fora do repositório, e lê-as no início de cada sessão. Foram guardadas 15 regras entre 27/11 e 01/12, cada uma depois de uma correção humana a um plano ou a uma ação do agente, com a issue de origem e o motivo. Por exemplo: editar os ficheiros com a ferramenta de edição, para o humano ver o diff (issue #8); nunca passar credenciais pela sessão (issue #22); `docker compose` só num projeto de teste (issue #16). As memórias ficam no portátil, fora do repositório, e por isso não se anexam: descrevem-se aqui em texto, e a 4.6 liga cada incidente à regra que originou.

As memórias são locais: ficam no portátil onde a sessão correu, e não passam para os outros membros nem para o repositório. As regras que valem para todos estão também no `CLAUDE.md` (por exemplo, as regras 1 a 4 de "Regras que o agente nunca pode quebrar"); as outras ficaram só na memória.

As memórias não dizem quem estava na sessão.

### 4.2.4 Prompts

O prompt da primeira tarefa (issue #2, 26/11), no início:

> Lê o CLAUDE.md. Tarefa: issue #2 — acrescentar o RabbitMQ e o Keycloak ao ambiente de dev em deploy/dev/docker-compose.yml. *[seguido dos requisitos, das restrições e da verificação, conforme a issue #2]*

(`prompts/prompts-m3.md`, sessão 1, 26/11; também no registo manual, `git show 24d4f6c:prompts/prompts-m3.md`, P-27.) O padrão é o de uma tarefa delegada com contexto: ler o `CLAUDE.md` e seguir a issue, com os requisitos, as restrições e a verificação.

**O registo manual parou aqui.** O registo dos prompts feito durante o trabalho e o `metricas/tarefas.csv` (uma só linha, a da tarefa 2) não tiveram nada depois da issue #2. Nos PRs que usam o modelo, a caixa "Prompts registados em `prompts/`" ficou por marcar em todos, exceto o PR #1 e o PR #3. A caixa "Linha registada em `metricas/tarefas.csv`" está marcada no PR #3 e no PR #5, mas a única linha do ficheiro era a da tarefa 2. No fim (tarefa #137), os prompts de todas as sessões do Claude Code, a partir de 26/11, foram recuperados dos registos locais do Claude Code, sem segredos e revistos à mão, e estão no `prompts/prompts-m3.md`, por sessão e com a data e a hora. O `tarefas.csv` foi reconstruído a 05/12 (8.1). A duração e o esforço de cada tarefa continuam sem medição. O resto do que se sabe sobre a interação com o agente vem do corpo dos PRs, das mensagens dos commits e das memórias (4.2.3).

Os prompts seguintes foram preparados numa conversa no claude.ai (um assistente sem acesso ao repositório, que também reviu os planos e os resumos do Claude Code e guiou os passos manuais, como a VPN, a metro-dev e a produção). Cada prompt termina com um bloco "Poupança" (o que ler, que testes correr, sem Docker no ambiente do utilizador, cobertura ≥70%, resumo em N linhas, commit local com #NN), porque as primeiras tarefas gastavam muitos tokens. A 8.8 trata o registo que falhou.

## 4.3 Tarefas delegadas e supervisão humana

### 4.3.1 Seis tarefas em detalhe

Seis issues, duas de cada membro, uma de cada área. Os dados vêm só do corpo de cada PR, dos commits e das reviews. O que o PR não diz fica como "não registado no PR".

| Issue / PR | Membro, área | O que o agente fez | O que os humanos fizeram | Revisor | Commits (trailer) |
| --- | --- | --- | --- | --- | --- |
| #2 / PR #3 | Diogo, infraestrutura | RabbitMQ e Keycloak no ambiente de dev, com versões fixas das imagens e `${VAR:-}` para o deploy não falhar | "Testado à mão: RabbitMQ healthy, login nas duas consolas, a fila persiste depois de `down`/`up`, e o Core e o Bilhetes continuam a responder" | bernardoesperanca | 0/1 |
| #37 / PR #41 | Diogo, produção | Workflow `promover-prod.yml`, `autorizar-prod.yml` partilhado, `deploy/prod/promover.sh` com smoke test e rollback, histórico das promoções | Prova na metro-prod, num comentário do autor: falha simulada com rollback, duas promoções com sucesso, um SHA sem run recusado. Plano: não registado no PR | tomascn24-hue | 6/6 |
| #16 / PR #54 | Bernardo, Core | Outbox do `PerturbacaoAlterada` na transação da escrita; relay com publisher confirms e `SKIP LOCKED`; RabbitMQ descartável na pipeline | Não registado no PR. Na verificação local houve um incidente (4.6, n.º 7) | Fandango29 | 6/6 |
| #55 / PR #56 | Bernardo, Web App | Páginas públicas (RF-01 a RF-06, RF-08, RF-12), cliente da API, proxy sem CORS, `data_servico` no Core | "Teste ponta a ponta com contentores descartáveis, sem compose nem `.env`". Plano: não registado no PR | Fandango29 | 7/7 |
| #22 / PR #31 | Tomás, identidade | Realm do Keycloak no repositório, import no arranque, script dos utilizadores de teste, README | Decisões no plano: realm escrito à mão e não exportado (a exportação inclui chaves privadas, RNF-10), sem volume, arranque manual na metro-dev; "O plano inicial propunha correr a verificação com as passwords dentro da sessão do agente; foi recusado". Verificação "por nós, à parte e com as credenciais fora da sessão do agente" (`kcadm`, script duas vezes, registo pelo browser) | Fandango29 | 3/3 |
| #26 / PR #64 | Tomás, Bilhetes | `POST /bilhetes` com `Idempotency-Key`, `ON CONFLICT` e `FOR SHARE`, pagamento simulado, ponto único do `BilheteEmitido` | "Prova de que os testes não passam sempre: sem o `ON CONFLICT` falham 3 testes, e sem o `FOR SHARE` falham 2". Plano: não registado no PR | Fandango29 | 5/5 |

As outras 29 tarefas estão no [`anexo-tarefas-delegadas.md`](anexo-tarefas-delegadas.md), uma linha por PR, com o mesmo critério.

### 4.3.2 Que tipos de tarefas foram delegados

Todas as áreas do projeto tiveram tarefas feitas com o agente: infraestrutura de dev e produção (PR #3, PR #7, PR #40, PR #41, PR #44), modelo de dados (PR #18, PR #30), endpoints do Core e do Bilhetes (PR #45 a PR #51, PR #63 a PR #66), segurança (PR #31, PR #50, PR #62), eventos (PR #54, PR #67), testes de integração (PR #53), pipeline (PR #38), observabilidade (PR #39), Web App (PR #33, PR #56, PR #68, PR #69, PR #71) e o próprio relatório (PR #57, parte 2, com 5 dos 6 commits com o trailer). Só dois PRs dizem "Feito à mão", sem o agente: o registo dos prompts (PR #1) e a estrutura do relatório (PR #5).

As decisões ficaram com os humanos. Os PRs registam várias decisões tomadas no plano, e não pelo agente: o passe mensal a 40,00 € (PR #30, "Decisões tomadas pelo grupo durante o plano"), o realm escrito à mão (PR #31), o script SQL das Notificações "tomada por nós, a pedido do agente" (PR #20), a convenção de eventos "acordada pelo grupo" (PR #42).

### 4.3.3 Commits feitos com o agente

Commits com o trailer `Co-Authored-By: Claude Opus 5.5`, por autor e por semana ISO, em todas as refs do repositório (`git log --all`), sem os 35 commits de merge e squash feitos pelo GitHub:

| Autor | Semana de 23 a 29/11 | Semana de 30/11 a 06/12 (contada até 01/12) | Total |
| --- | --- | --- | --- |
| Bernardo | 14 de 14 | 47 de 48 | 61 de 62 |
| Diogo | 32 de 36 | 5 de 5 | 37 de 41 |
| Tomás | 13 de 13 | 47 de 47 | 60 de 60 |

Fonte: `git log --all -i --grep='Co-Authored-By: Claude' --format='%cn|%an|%ad' --date=format:'%G-W%V'`, sem as linhas com o committer `GitHub`. Os 39 commits do Diogo das semanas 43 a 47 não têm o trailer: são da M1, da M2 e da preparação da entrega final, antes da primeira tarefa com o Claude Code. A contagem só inclui os branches que ainda existem no repositório local ou no GitHub.

O trailer mostra que o agente participou no commit, não quanto do conteúdo escreveu. O trailer nomeia o modelo: Opus 5.5 até 01/12 e, a partir de 03/12, também Sonnet 5.5 (`git log --all`).

## 4.4 Como o trabalho do agente foi verificado

Nenhum resultado do agente foi aceite só porque o agente o dava como certo. A estratégia de testes, a cobertura e a análise estática estão na parte 5, e os gates da pipeline na parte 6. Aqui fica só o que é próprio do trabalho com o agente.

- **Revisão do plano antes da execução.** O plano era lido e corrigido antes de o agente mexer em ficheiros. Sete PRs registam correções ao plano, desvios durante a execução ou propostas recusadas (PR #7, PR #18, PR #20, PR #30, PR #31, PR #33, PR #39; anexo). Exemplo do PR #30: "O plano foi corrigido antes de ser executado: chave de idempotência única por passageiro (e não global), coluna do preço pago no bilhete, regra de coerência da validade escrita como igualdade de booleanos (um CHECK que dá NULL deixa passar a linha), e teste do SQL tornado obrigatório."
- **Prova de que os testes podem falhar.** Para evitar testes gerados que passam sempre, o código era partido de propósito e os testes tinham de falhar. Por exemplo: "sem o `ON CONFLICT` falham 3 testes, e sem o `FOR SHARE` falham 2" (PR #64); "com o `_depois_de_emitir` vazio, falham 11 dos 13 testes novos" (PR #67); "com o `LEAST` trocado por `COALESCE`, falha o teste de integração da vigência (os testes unitários não apanhavam este erro). O código foi reposto no fim (`git diff` vazio)" (PR #53). Também nos PRs #63, #65 e #66.
- **Medir antes de confiar num número.** No PR #38, "o agente mediu a cobertura antes de mudar nada e descobriu que, por omissão, o Vitest só conta os ficheiros importados pelos testes: a Web App aparecia com 100% mas tinha 50%". A medição passou a incluir todo o `src/`, "sem baixar o limite nem excluir ficheiros". A prova foi feita na pipeline, num ramo descartável que falhou a 50%.
- **Testes manuais pelos humanos.** Os passos com credenciais e com o browser foram feitos pelos membros, fora da sessão do agente: o Keycloak com `kcadm` e o registo pelo browser (PR #31); o login com o Keycloak real, o PKCE, o storage e o RF-51 com tokens reais (PR #68); a compra, a repetição com a mesma chave, o QR e os 360 px (PR #69).
- **Verificação automática do que o `CLAUDE.md` pede.** As cópias partilhadas entre serviços são comparadas pela pipeline (`scripts/verificar-copias.sh`, PR #62), em vez de se confiar que o agente as altera todas.
- **Aprovação cruzada.** Desde o planeamento da entrega final, cada PR precisa de 1 aprovação ("Pull requests com 1 aprovação, ao contrário da M2", `git show 24d4f6c:prompts/prompts-m3.md`, P-07). Os 35 PRs do anexo têm a aprovação de outro membro. Nenhum tem comentários de revisão nem texto na aprovação (`gh pr view <n> --json comments,reviews`; `gh api repos/…/pulls/<n>/comments`). Por isso, não há registo do que cada revisor viu ou pediu para mudar.

A 8.8 conclui que a revisão do colega funcionou mais como confirmação do que como deteção de defeitos.

## 4.5 Segurança no trabalho com agentes

O agente trabalhou com acesso ao repositório, aos contentores locais e ao terminal, e por isso as regras de segurança ficaram por escrito antes da primeira tarefa. A secção "Regras que o agente nunca pode quebrar" existe desde a primeira versão do `CLAUDE.md` (`354d1aa`):

1. "Nunca escrever passwords, tokens ou chaves em ficheiros do repositório. Segredos só em `.env` (ignorado pelo Git) ou nos GitHub Secrets."
2. "Nunca editar ou ler o conteúdo de ficheiros `.env`."
3. "Nunca reescrever o histórico (`git push --force`, `git rebase` de commits publicados)."
4. "Nunca fazer push diretamente para a `main`: trabalhar sempre num branch."
5. "Nunca apagar ou desativar testes para fazer a pipeline passar."
6. "Não acrescentar funcionalidades que a tarefa não pede."

As regras 3 e 4 também são impostas pelo GitHub: desde a M2, a `main` tem as regras "Restrict deletions" e "Block force pushes" (`git show 778284c:prompts/prompts-m2.md`, P-56 e P-57), e na entrega final passou a exigir pull requests com uma aprovação (`git show 24d4f6c:prompts/prompts-m3.md`, P-07).

Outras regras vieram das correções durante o trabalho (memórias do Claude Code e 4.6):

- **O `.env` nunca é tocado.** No PR #7, o plano do agente previa testar "com o .env fora do caminho", e isso foi recusado. As verificações com o compose usam um ficheiro de ambiente falso (por exemplo, "`docker compose config` com um projeto de teste e variáveis falsas", PR #62).
- **As credenciais nunca passam pela sessão.** Os passos com passwords são corridos pelos membros, num terminal à parte, com comandos sem valores que as leem com `read -s` (PR #31; memórias do Claude Code). Os scripts do repositório seguem a mesma regra: as passwords dos testes de integração são geradas no job e mascaradas (`CLAUDE.md`, "Stack"), e o `deploy.sh` passa a password do RabbitMQ ao `curl` "pelo stdin, por isso não aparece nos logs nem nos argumentos" (PR #44).
- **Sem push nem PR pelo agente.** O agente faz só commits locais; o push e o PR são dos membros, depois de verem o trabalho (memórias, issue #8).
- **Os testes nunca mexem no ambiente de dev.** `docker compose` só com um projeto de teste (`-p` próprio) e um `--env-file` falso; os contentores e as redes de teste têm a etiqueta `metro.testes=<serviço>` e os restos são apagados só por essa etiqueta; os testes de integração só apagam o esquema numa base chamada `metro_testes`, e há um teste que prova que recusam outra (`CLAUDE.md`, "Stack"; PR #53; memórias do Claude Code).
- **Nada sensível nos logs.** O token, os cabeçalhos, a chave de idempotência e o código do bilhete nunca são registados (`CLAUDE.md`, "Logs e ID de correlação" e "Compra de bilhetes"). Foi um teste do PR #39 que mostrou que o `httpx`, em INFO, registava "o URL completo, com emails e tokens da query string".

Além das regras escritas, a supervisão foi feita na sessão: plan mode com revisão humana do plano antes de implementar, aprovação manual de cada edição (nunca o modo automático) e comandos com segredos fora da sessão do agente (`read -s` no terminal do humano). A configuração das permissões do Claude Code não está no repositório. As provas pesadas (migrações, blue-green, falhas, carga) foram corridas pelo humano na metro-dev, não pelo agente.

## 4.6 Incidentes e o que mudou

Os incidentes abaixo são só os que têm evidência no repositório (commits, PRs, `CLAUDE.md`) ou nas memórias do Claude Code (4.2.3). A coluna "Origem" diz quem propôs ou fez o que correu mal, quando a fonte o diz. Nenhum chegou à produção, exceto o n.º 13 (logs do nginx).

| N.º | Issue | O que aconteceu | Origem | Impacto | Correção e regra nova | Fonte |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | #6 | O plano previa testar o `deploy.sh` "com o .env fora do caminho" | Claude Code (plano) | Nenhum: recusado antes da execução | Regra 2 do `CLAUDE.md` aplicada; testes com valores fictícios | PR #7 |
| 2 | #8 | Ficheiros do repositório alterados por comandos de shell (`cat >>`, heredocs), que não mostram o diff ao humano que aprova | Claude Code | O humano aprovava sem ver a alteração | Alterações só com a ferramenta de edição; a shell só para correr e verificar | Memórias do Claude Code, "Editar ficheiros com a ferramenta de edição" |
| 3 | #8 | `CHECK` do `atraso_min` que deixava passar um atraso sem minutos (um `CHECK` que dá NULL é aceite); na revisão, foi "recusada uma versão de um teste que passava quando devia falhar" | Claude Code, no `CHECK` ("um erro do agente"); no teste, não registado | Nenhum: encontrado na verificação, antes do merge | `CHECK ((tipo = 'atraso') = (atraso_min IS NOT NULL))`; a mesma forma pedida no plano do PR #30 | PR #18; PR #30 |
| 4 | #19 | "O auto mode ficou ligado por engano no início da sessão" | Não registado | "só correram comandos de leitura, e foi desligado antes de qualquer edição" | Aprovação manual reposta | PR #20 |
| 5 | #22 | O plano propunha correr a verificação do Keycloak com as passwords dentro da sessão do agente | Claude Code (plano) | Nenhum: recusado | Credenciais fora da sessão: comandos sem valores, com `read -s`, num terminal à parte | PR #31; memórias do Claude Code, "Credenciais fora da sessão" |
| 6 | #23 | Um teste "RNF-19: sem largura fixa acima de 360 px" que, com o jsdom, "passaria sempre"; imagens sem versão exata; lockfile gerado no portátil | Claude Code (plano) | Nenhum: corrigido no plano | Nenhum teste que não possa falhar nem com um ID de requisito que não prova; versões exatas confirmadas com `docker manifest inspect`; lockfile num contentor | PR #33; memórias do Claude Code, "Testes e imagens honestos" |
| 7 | #16 | Na "verificação local", `docker compose up -d --build core core-db` em `deploy/dev`, sem `-p` nem ficheiro de ambiente falso | Claude Code | Reconstruiu a imagem local do Core, recriou o contentor `core` do ambiente de dev local, reiniciou o `core-db` e usou o `.env` real, sem isso ter sido pedido | Nenhum comando `docker compose` sobre o projeto de dev local; só num projeto de teste com `-p` e `--env-file` falso; perguntar antes de tocar no ambiente local | Memórias do Claude Code, "Compose só num projeto de teste" |
| 8 | #24 | Números de requisitos errados no plano (RF-22, RF-23 e RF-25 para os papéis dos bilhetes), por ler a especificação com `pdftotext -layout`, que desalinha a coluna dos IDs | Claude Code | Corrigido no plano, contra as issues #25 a #28 | Confirmar os IDs com `pdftotext -raw`; se a especificação e a issue divergirem, perguntar | Memórias do Claude Code, "Números dos requisitos" |
| 9 | #25 | A RNF-10 citada nas mensagens de erro e na secção de logs do Bilhetes. A RNF-10 "é sobre segredos fora do repositório, não sobre mensagens de erro nem logs" | Não registado | Rastreabilidade errada num comentário de código e num teste | Commit `b02331c`: a regra "de não repetir o valor recebido fica escrita sem ID, porque nenhum requisito a cobre" | `b02331c` (`services/bilhetes/app/tipos_bilhete.py`, `tests/test_rf21_tipos_bilhete.py`) |
| 10 | #59 | Contagens diferentes dos testes do relay a mover (23 numa pergunta, 19 no plano) | Claude Code | Risco de um teste desaparecer sem ninguém ver | Contar com exatidão, tabela nome antigo → nome novo e totais do `pytest --collect-only` antes e depois. O PR regista "19 testes, todos mantidos" e "632 → 633" | Memórias do Claude Code, "Mover testes com uma lista"; PR #67 |
| 11 | #27 | Somar horas de relógio dava 23 ou 25 horas ao passe diário na mudança de hora | Não registado | Nenhum: "os testes apanharam esse erro" | Contas de tempo em UTC; "Prova de falha: voltar a somar horas de relógio faz falhar 4 testes" | PR #65; `CLAUDE.md`, "Estado e validade do bilhete" |
| 12 | — | O IP da metro-dev mudou depois de um reinício | Ambiente (VM do DEI) | A documentação, o realm de dev e o `KEYCLOAK_ISSUER` da metro-dev ficaram com o IP antigo | IP atualizado e aviso de que pode mudar até o DEI o fixar | Secção 8.9; PR #44 ("O redirect URI do realm de dev continua no IP antigo"); PR #50; memórias do Claude Code, "IP da metro-dev" |
| 13 | #37 | Logs de acesso duplicados no nginx de produção: o `access_log` da imagem e o nosso somavam-se no `http`, e "cada pedido saía duas vezes, uma delas com a query string" | Não registado | Na produção, entre o PR #40 (28/11) e o PR #41 (29/11), a query string ficou nos logs de acesso (RNF-12) | `access_log` dentro de cada `server`; regra no `CLAUDE.md` ("Produção") | `3897ff1`; PR #41 |
| 14 | — | `partialImport` do Keycloak com `ifResourceExists=OVERWRITE` "apaga e recria os papéis do realm […] e os utilizadores perdem todos os papéis". A sugestão veio da conversa de planeamento no claude.ai, e não do Claude Code. | claude.ai | "Foi testado contra o Keycloak 26.4.7"; "Em produção isso tirava o acesso a todos os passageiros" | "Nunca usar `partialImport` com `ifResourceExists=OVERWRITE`"; só `SKIP` para acrescentar | `deploy/prod/README.md:303`; `CLAUDE.md`, "Produção" |

O n.º 9 é do mesmo tipo do n.º 8: o agente associar um requisito a uma coisa que ele não cobre. Nos dois, a correção foi voltar à especificação.

Antes do Claude Code, o registo da M2 já tinha 12 erros e problemas, 7 com origem no assistente do claude.ai (por exemplo, "Versões de ações do GitHub descontinuadas", "`git add` com um ficheiro já removido; commit sem o código"). Estão no "Resumo" desse registo, no commit `778284c` (`git show 778284c:prompts/prompts-m2.md`).

## 4.7 Evolução do uso dos agentes ao longo do projeto

O uso da IA passou de uma conversa, com o contexto copiado à mão, para um agente dentro do repositório, com o contexto escrito e cada vez mais regras. As tarefas também cresceram: as primeiras mexiam num serviço, as últimas em dois ou três ao mesmo tempo.

| Período | Como a IA foi usada | Evidência |
| --- | --- | --- |
| M1 (outubro) | Conversa no claude.ai, com o PDF do enunciado em anexo: tradução, explicação, requisitos e ambiguidades em falta, arquitetura | `prompts/prompts.md` |
| M2 (04 e 05/11) | A mesma conversa, com o repositório em zip e o output do terminal colado. A equipa corria os comandos e copiava o código. 58 prompts e 12 erros registados | `git show 778284c:prompts/prompts-m2.md`, "Resumo" |
| 17 e 19/11 | Planeamento da entrega final no claude.ai; preparação do trabalho com agentes: `CLAUDE.md`, modelos de issue e de PR, registo de métricas | `git show 24d4f6c:prompts/prompts-m3.md`; `354d1aa` |
| 26/11 | Primeira tarefa com o Claude Code (issue #2), em plan mode e com aprovação manual | `prompts/prompts-m3.md`, sessão 1; PR #3 |
| 27/11 a 01/12 | Uma issue por tarefa, por branch e por PR, nos três membros. 15 regras guardadas na memória e 23 alterações ao `CLAUDE.md`, dentro dos PRs | Memórias do Claude Code; 4.2.1 |
| 30/11 e 01/12 | Tarefas que atravessam serviços: a validação dos tokens copiada para o Bilhetes e as Notificações, com a verificação das cópias na pipeline (#24); o outbox e o relay partilhados pelo Core e pelo Bilhetes, com o Core a manter os seus 19 testes do relay (#59) | PR #62; PR #67 |

**Mais contexto escrito, menos correções repetidas.** Pela data da última alteração, as regras da memória distribuem-se assim: 27/11 (duas regras, issue #8), 28/11 (uma, issue #23), 29/11 (três: issues #22 e #37 e a mudança de IP), 30/11 (seis), 01/12 (três). Algumas foram pedidas outra vez depois de guardadas: a regra das proteções nos testes destrutivos foi acrescentada pelo humano ao plano da #52 e pedida "outra vez na #26", e por isso passou a ir para o plano "sem ser pedida" (memórias do Claude Code, "Proteções nos testes destrutivos").

**Prova de falha.** A "prova de que os testes não passam sempre", com o código da aplicação partido de propósito e reposto no fim, aparece pela primeira vez no PR #53 (issue #52, 30/11) e repete-se nos PR #63 a PR #67. Antes, o PR #18 regista um teste recusado porque "passava quando devia falhar", e o PR #38 prova o limite de cobertura num ramo descartável.

**Menos registo do processo.** Ao mesmo tempo, o registo do processo diminuiu. A primeira tarefa teve o prompt registado à mão e uma linha no `tarefas.csv`; as seguintes não tiveram (os prompts foram recuperados no fim, 4.2.4). Os 11 primeiros PRs dizem como o agente foi usado; os 24 seguintes não (4.2.2 e 4.2.4).

**Volume.** Na semana de 23 a 29/11, os três membros fizeram 59 commits com o trailer; na semana de 30/11 a 06/12 (contada até 01/12), 99 (4.3.3).

**Depois de 01/12.** O Opus passou a ser usado em plan mode para planear as tarefas de maior risco (por exemplo, #76, #77, #106 e #109) e o Sonnet a implementar (trailer a partir de 03/12). Cada prompt passou a terminar com o bloco "Poupança" (4.2.4), para gastar menos tokens. As provas pesadas (migrações, blue-green, falhas, carga) passaram a ser corridas pelo humano na metro-dev, não pelo agente. A 8.8 trata o registo do processo que falhou.

## 4.8 Reflexão

> Esta secção é a opinião da equipa. Os factos de apoio estão nas secções anteriores e na parte 8.

**O que correu bem.** O agente foi muito eficaz em código com critério de aceitação verificável (31 de 48 tarefas em autonomia alta, 8.8). O controlo mais barato e mais útil foi a revisão do plano pelo humano, antes de o agente mexer em ficheiros, com a aprovação de cada edição, a prova de falha dos testes (4.4) e as provas pesadas corridas pelo humano na metro-dev. A tarefa #109 (testes de falha) passou à primeira, com critério de aceitação verificável.

**O que correu mal.** O agente foi menos fiável onde depende de factos do ambiente (IPs, portas, condições dadas), como na #106, a tarefa com mais defeitos de revisão (4 defeitos), e nas afirmações sobre o estado do mundo (8.8). Do lado do processo, a maior falha foi o registo: o registo manual dos prompts e o `tarefas.csv` pararam na #2, e os prompts só foram recuperados no fim, dos registos locais (4.2.4) e as revisões dos PRs não deixaram comentários (4.4). Os incidentes com o agente estão na 4.6 (por exemplo, o `docker compose` no ambiente de dev local, n.º 7, e os números dos requisitos, n.º 8 e 9).

**O que fariam diferente.** Registar o `tarefas.csv` no fecho de cada PR, automaticamente, e medir a duração e o número de prompts por tarefa desde o primeiro dia; escrever no plano as condições dadas (IPs, o que não se pode alterar) como lista de verificação; e dar à revisão do colega uma lista de verificação ou fazê-la mais cedo, no plano (8.8).
