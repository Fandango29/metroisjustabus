# 4. Processo de desenvolvimento com IA e agentes

> Responsável: Tomás. O enunciado pede: ferramentas e modelos usados, como os agentes foram configurados e que contexto receberam, que tipos de tarefas lhes foram delegadas, e como o uso dos agentes evoluiu ao longo do projeto.

Na M1, na M2 e no planeamento da entrega final, a equipa usou o Claude Opus 5.5 numa conversa no claude.ai. Na entrega final, a partir de 26/11, o código, os testes, a infraestrutura e a documentação foram feitos com o Claude Code, uma tarefa por issue, por branch e por pull request. O agente recebeu o contexto por três vias: o `CLAUDE.md`, que passou de 83 para 219 linhas em 24 commits; as issues, escritas com um modelo próprio; e regras guardadas na memória do Claude Code depois de cada correção. Os PRs registam quatro pontos de controlo humano: o plano do agente, revisto e corrigido antes de ser executado; a aprovação manual de cada edição e de cada comando; os testes manuais, feitos fora da sessão do agente quando precisavam de credenciais; e a aprovação de cada pull request por outro membro. 153 dos 157 commits dos 34 pull requests fundidos têm o trailer `Co-Authored-By: Claude Opus 5.5`. Há duas falhas de registo: o registo verbatim dos prompts e o `metricas/tarefas.csv` param na issue #2, e as revisões dos PRs não deixaram comentários escritos.

## 4.1 Ferramentas e modelos

| Fase | Ferramenta e modelo | Para quê | Fonte |
| --- | --- | --- | --- |
| M1 (outubro) | Claude Opus 5.5, claude.ai | Tradução e explicação do enunciado, requisitos e ambiguidades em falta, divisão do enunciado, proposta de arquitetura | `prompts/prompts.md`, P-01 a P-07 |
| M2 (04 e 05/11) | Claude Opus 5.5, claude.ai, numa só conversa | Plano da M2, serviços Core e Bilhetes, testes, Dockerfile, compose, workflows, script de deploy | `prompts/prompts-m2.md`, cabeçalho |
| Planeamento da entrega final (17, 19 e 26/11) | Claude Opus 5.5, claude.ai, na mesma conversa | Plano da entrega final, tarefas por pessoa, pedido das VMs, `CLAUDE.md`, modelos de issue e de PR, registo de métricas | `prompts/prompts-m3.md`, cabeçalho |
| Entrega final, a partir de 26/11 | Claude Code 2.1.332, Opus 5.5, conta Claude Pro | Implementação das issues, no repositório, em plan mode e depois com aprovação manual | `prompts/prompts-m3.md:240`; corpo dos PRs (anexo) |

A escolha do Claude Code foi uma decisão do grupo, tomada quando o assistente do claude.ai perguntou que agente usar antes de planear a entrega final ("Agente: Claude Code", `prompts/prompts-m3.md`, P-03).

A diferença entre as duas ferramentas está no acesso ao repositório. No claude.ai, o contexto era copiado à mão para a conversa: "repositório do projeto (zip), enunciado, especificação da M1, resumos das aulas teóricas, e o output do terminal e da pipeline" (`prompts/prompts-m2.md`, cabeçalho). O Claude Code trabalha dentro do repositório: lê os ficheiros, propõe um plano, edita e corre comandos, e cada edição e cada comando precisam de aprovação.

**Modo de permissões.** A primeira tarefa com o Claude Code (issue #2) foi feita "em plan mode e depois com aprovação manual de cada alteração" (`prompts/prompts-m3.md:240`). Os PRs que descrevem como foram feitos dizem o mesmo: "Plan mode com aprovação manual de cada edição e comando" (PR #18, PR #20) ou "Plan mode com aprovação manual" (PR #30, PR #31, PR #33, PR #38, PR #39). Há uma exceção registada: no PR #20, "o auto mode ficou ligado por engano no início da sessão: só correram comandos de leitura, e foi desligado antes de qualquer edição" (4.6). A configuração das permissões do Claude Code (o que é permitido sem perguntar e o que é recusado) não está no repositório.

[a completar pelo Tomás: que versão do Claude Code e que modelo usou cada membro depois de 26/11? O registo só tem a versão da sessão da issue #2.]

[a completar pelo Tomás: que regras havia para o agente ler ficheiros fora da pasta do projeto (por exemplo, pedia aprovação, ou estava recusado)? Não há evidência no repositório.]

[a completar pelo Tomás: além do caso do PR #20, o modo automático (auto-accept) chegou a ser usado? Se nunca foi, dizê-lo aqui.]

## 4.2 Configuração e contexto dos agentes

### 4.2.1 O `CLAUDE.md`

O `CLAUDE.md`, na raiz do repositório, é lido pelo Claude Code no início de cada sessão. A primeira versão foi feita na conversa de planeamento no claude.ai (`prompts/prompts-m3.md`, cabeçalho: "Artefactos produzidos com apoio da IA: … `CLAUDE.md`") e entrou no repositório no commit `354d1aa` (19/11), com os modelos de issue e de PR e o registo de métricas. Tinha 83 linhas e 7 secções: O projeto, Arquitetura, Stack, Comandos, Convenções, Regras que o agente nunca pode quebrar e Quando uma tarefa está feita.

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

O modelo de PR só foi seguido nos primeiros PRs: 11 dos 34 PRs fundidos têm a secção "Como foi feito": os 11 primeiros, do PR #1 ao PR #39. Os seguintes descrevem o que muda e a verificação, mas não dizem como o agente foi usado (anexo).

### 4.2.3 Memórias do Claude Code

Além do `CLAUDE.md`, o Claude Code guarda regras na sua memória, fora do repositório, e lê-as no início de cada sessão. Foram guardadas 15 regras entre 27/11 e 01/12, cada uma depois de uma correção humana a um plano ou a uma ação do agente, com a issue de origem e o motivo. Por exemplo: editar os ficheiros com a ferramenta de edição, para o humano ver o diff (issue #8); nunca passar credenciais pela sessão (issue #22); `docker compose` só num projeto de teste (issue #16). O texto completo está em [`anexo-memorias-agente.md`](anexo-memorias-agente.md), e a 4.6 liga cada incidente à regra que originou.

As memórias são locais: ficam no computador onde a sessão correu, e não passam para os outros membros nem para o repositório. As regras que valem para todos estão também no `CLAUDE.md` (por exemplo, as regras 1 a 4 de "Regras que o agente nunca pode quebrar"); as outras ficaram só na memória.

[a completar pelo Tomás: as memórias do anexo foram criadas em que computador ou computadores, e por quem? Os outros membros tinham memórias próprias? As memórias não dizem quem estava na sessão.]

### 4.2.4 Prompts

O único prompt do Claude Code no registo do repositório é o da primeira tarefa (issue #2), citado aqui tal como está no registo:

> Lê o CLAUDE.md. Tarefa: issue #2 — acrescentar o RabbitMQ e o Keycloak ao ambiente de dev em deploy/dev/docker-compose.yml. *[seguido dos requisitos, restrições e verificação, conforme a issue #2]*

(`prompts/prompts-m3.md`, P-27.) O padrão é o de uma tarefa delegada com contexto: ler o `CLAUDE.md` e seguir a issue, com os requisitos, as restrições e a verificação.

**O registo parou aqui.** O registo verbatim dos prompts (`prompts/prompts-m3.md`) e o `metricas/tarefas.csv` (uma só linha, a da tarefa 2) não têm nada depois da issue #2. Nos PRs que usam o modelo, a caixa "Prompts registados em `prompts/`" ficou por marcar em todos, exceto o PR #1 e o PR #3. A caixa "Linha registada em `metricas/tarefas.csv`" está marcada no PR #3 e no PR #5, mas a única linha do ficheiro é a da tarefa 2. Faltam, por isso, os prompts, as iterações e o tempo de cada tarefa. O que se sabe sobre a interação com o agente vem do corpo dos PRs, das mensagens dos commits e das memórias (4.2.3).

[a completar pelo Tomás: como era, em geral, o prompt inicial de cada tarefa depois da #2 (por exemplo, "Lê o CLAUDE.md. Tarefa: issue #N" seguido da issue)? E porque é que o registo dos prompts e o `tarefas.csv` pararam?]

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

As outras 28 tarefas estão no [`anexo-tarefas-delegadas.md`](anexo-tarefas-delegadas.md), uma linha por PR, com o mesmo critério.

### 4.3.2 Que tipos de tarefas foram delegados

Todas as áreas do projeto tiveram tarefas feitas com o agente: infraestrutura de dev e produção (PR #3, PR #7, PR #40, PR #41, PR #44), modelo de dados (PR #18, PR #30), endpoints do Core e do Bilhetes (PR #45 a PR #51, PR #63 a PR #66), segurança (PR #31, PR #50, PR #62), eventos (PR #54, PR #67), testes de integração (PR #53), pipeline (PR #38), observabilidade (PR #39), Web App (PR #33, PR #56, PR #68, PR #69) e o próprio relatório (PR #57, parte 2, com 5 dos 6 commits com o trailer). Só dois PRs dizem "Feito à mão", sem o agente: o registo dos prompts (PR #1) e a estrutura do relatório (PR #5).

As decisões ficaram com os humanos. Os PRs registam várias decisões tomadas no plano, e não pelo agente: o passe mensal a 40,00 € (PR #30, "Decisões tomadas pelo grupo durante o plano"), o realm escrito à mão (PR #31), o script SQL das Notificações "tomada por nós, a pedido do agente" (PR #20), a convenção de eventos "acordada pelo grupo" (PR #42).

### 4.3.3 Commits feitos com o agente

Commits com o trailer `Co-Authored-By: Claude Opus 5.5`, por autor e por semana ISO, em todas as refs do repositório (`git log --all`), sem os 35 commits de merge e squash feitos pelo GitHub:

| Autor | Semana 48 (23 a 29/11) | Semana 49 (30/11 a 06/12) | Total |
| --- | --- | --- | --- |
| Bernardo | 14 de 14 | 47 de 48 | 61 de 62 |
| Diogo | 32 de 36 | 5 de 5 | 37 de 41 |
| Tomás | 13 de 13 | 47 de 47 | 60 de 60 |

Fonte: `git log --all -i --grep='Co-Authored-By: Claude' --format='%cn|%an|%ad' --date=format:'%G-W%V'`, sem as linhas com o committer `GitHub`. Os 39 commits do Diogo das semanas 43 a 47 não têm o trailer: são da M1, da M2 e da preparação da entrega final, antes da primeira tarefa com o Claude Code. A contagem só inclui os branches que ainda existem no repositório local ou no GitHub.

O trailer mostra que o agente participou no commit, não quanto do conteúdo escreveu. [a completar pelo Tomás: o trailer foi posto pelo Claude Code em todos os commits que ele fez? Houve commits feitos à mão que o mantiveram, ou commits do agente sem ele?]
