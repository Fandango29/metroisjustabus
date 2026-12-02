# 6. Processo de CI/CDE/CD

> Responsável: Diogo. O enunciado pede: arquitetura da pipeline, gates de validação, criação e promoção de artefactos, deploy em dev e em produção, e mecanismos para lidar com builds ou deploys falhados.

Cada serviço tem a sua pipeline, e as quatro usam o mesmo workflow reutilizável (`servico.yml`). Um commit na `main` passa por 9 gates até ficar no ambiente de dev, e por mais 2 antes de tocar na produção, onde ainda há um smoke test com rollback automático. O artefacto é uma imagem no GHCR com a etiqueta do SHA do commit: a mesma imagem vai do dev para a produção, sem novo build, e o `/version` de cada serviço devolve esse SHA. Entre 04/11 e 02/12 houve 203 execuções e 6 falhas, todas provocadas de propósito para provar um mecanismo: 2 bloqueios por testes, 3 rollbacks por smoke test simulado e 1 promoção recusada (6.5, 6.6). Na produção houve só 3 promoções, todas do Core e todas de provas: mostram que o mecanismo funciona, mas ainda não são métricas de entrega.

## 6.1 Arquitetura da pipeline

O diagrama está em 2.3.4. Aqui fica o detalhe.

| Workflow | Gatilho | O que faz | Runner |
| --- | --- | --- | --- |
| `ci-cd-core.yml`, `ci-cd-bilhetes.yml`, `ci-cd-notificacoes.yml`, `ci-cd-web.yml` | `push` que altere a pasta do serviço, `deploy/dev/**`, o próprio workflow ou o `servico.yml`; `workflow_dispatch` com `simular_falha_smoke_test` | Chama o `servico.yml` com os inputs do serviço | — |
| `servico.yml` (`workflow_call`) | Chamado pelos quatro acima | 4 jobs: `testes` → `imagem` → `deploy-dev` → `testes-sistema` | `[self-hosted, dev]` |
| `arranque-prod.yml` | Só `workflow_dispatch` | Arranque do ambiente de produção completo, com os 4 SHAs | `[self-hosted, prod]` |
| `promover-prod.yml` | Só `workflow_dispatch` (`servico`, `sha`, `simular_falha`) | Promoção de um serviço para produção | `ubuntu-latest` (verificação) e `[self-hosted, prod]` |
| `autorizar-prod.yml` (`workflow_call`) | Chamado pelos dois de produção | Confirma que quem lançou é um dos três membros do grupo | `ubuntu-latest`, sem segredos |

Fonte: `.github/workflows/`.

- **Um serviço, uma pipeline (RNF-15).** Os `paths` fazem com que um commit só no Bilhetes não teste nem implante o Core. Um commit em `deploy/dev/**` ou no `servico.yml` dispara os quatro. O `scripts/verificar-copias.sh` está nos `paths` dos três serviços Python, porque compara ficheiros que eles partilham. Fonte: `on.push.paths` de cada `ci-cd-<serviço>.yml`.
- **O que muda por serviço são só os inputs.** A Web App passa `comando_lint: npm run lint` e `comando_testes: npm run test:cobertura`; os serviços Python usam os valores por omissão (`ruff check .` e `pytest … --cov-fail-under=70`). O Core e o Bilhetes passam ainda `init_db_testes`, `imagem_postgres_testes` e `imagem_rabbitmq_testes`, para os testes de integração. Fonte: `servico.yml`, `inputs`; `ci-cd-core.yml`, `ci-cd-web.yml`.
- **Os jobs de dev só correm em dois casos.** Em qualquer branch correm os testes e o build da imagem. Só na `main` a imagem é publicada e correm o deploy e os testes de sistema (`if: github.ref == 'refs/heads/main'`). Fonte: `servico.yml`, jobs `imagem`, `deploy-dev` e `testes-sistema`.
- **Runners self-hosted nas VMs do DEI.** Os jobs que precisam do Docker do ambiente correm no runner da VM (`[self-hosted, dev]` ou `[self-hosted, prod]`). A autorização e a verificação do SHA correm em `ubuntu-latest`: se falharem, a VM de produção não chega a ser usada. Fonte: `runs-on` em `servico.yml`, `promover-prod.yml` e `autorizar-prod.yml`.
- **Concurrency.** Cada `ci-cd-<serviço>.yml` tem o grupo `ci-cd-<serviço>`, sem cancelar o run em curso: o deploy e os testes de sistema de um run não se cruzam com os de outro run do mesmo serviço. Serviços diferentes podem correr em paralelo. O arranque e a promoção partilham o grupo `producao`: nunca há dois deploys em produção ao mesmo tempo. Fonte: `concurrency` nos workflows; `tests-sistema/README.md`, "Concurrency".

## 6.2 Gates de validação

Um gate falhado faz falhar o job, e os jobs seguintes (`needs`) não correm.

| # | Gate | Job | O que bloqueia | Fonte |
| --- | --- | --- | --- | --- |
| 1 | Cópias partilhadas iguais (`verificar-copias.sh`) | `testes` | Um ficheiro partilhado (autenticação, logs, métricas, outbox) alterado só num serviço | `servico.yml`, passo "Cópias partilhadas iguais"; PR #62 |
| 2 | Configuração do Prometheus (`promtool check config`, `check rules`, `test rules`) | `testes` | Uma configuração ou regra de alerta inválida, ou uma regra que não passa nos 4 casos de teste (o `deploy.sh` de qualquer serviço aplica esta configuração) | `servico.yml` l.67–79; PR #78 |
| 3 | Migrações do esquema (`testes-migracoes/testar.sh`, 10 casos) | `testes` (Core e Bilhetes) | Uma alteração ao `migrar.sh` que reaplica scripts, aceita um script editado ou deixa uma migração a meio | `servico.yml` l.85–89; PR #80 |
| 4 | Lint (`ruff check .` ou `npm run lint`) | `testes` | Erros de lint | `servico.yml`, passo "Lint" |
| 5 | Testes, com cobertura mínima de 70% (RNF-18) | `testes` | Um teste falhado, ou cobertura abaixo de 70%. No Core e no Bilhetes inclui os testes de integração contra um PostgreSQL e um RabbitMQ descartáveis, criados no job e sempre removidos no fim. A percentagem vai para o resumo do job, também quando falha | `servico.yml` l.100–212 |
| 6 | Build da imagem final | `imagem` | Uma imagem que não se constrói (também nos branches) | `servico.yml` l.227–233 |
| 7 | Migração no deploy (Core e Bilhetes) | `deploy-dev` | Uma migração que falha na base de dev: o deploy para antes de recriar o serviço | `deploy/dev/deploy.sh` l.237–248 |
| 8 | Smoke test em dev (`/health` e `/version` com o SHA) | `deploy-dev` | Uma versão que não arranca ou não responde: rollback para a anterior e job falhado | `deploy/dev/deploy.sh` l.84–109 e 257–279 |
| 9 | Testes de sistema (47 testes, só leitura, sem login) | `testes-sistema` | O ambiente de dev inteiro: `/health` dos quatro serviços, `/version` com o SHA do run, consultas públicas, SPA e `/config.json`, 401 nas rotas protegidas | `servico.yml` l.291–321; `tests-sistema/README.md`; PR #79 |
| 10 | Quem lançou é um dos três membros do grupo | `autorizar` (produção) | Uma conta de fora do grupo, antes de qualquer segredo ser usado | `autorizar-prod.yml` |
| 11 | O SHA tem um run com sucesso de `ci-cd-<serviço>.yml` na `main` | `verificar` (promoção) | Um SHA que não passou pelos gates 1 a 9 (um run com o smoke test simulado acaba em falha e não conta) | `promover-prod.yml` l.44–69 |

Na própria produção, o `promover.sh` faz ainda um smoke test pelo nginx, com rollback automático (6.5).

Os gates 7 e 8 dependem do ambiente de dev, e o 9 depende dos quatro serviços juntos: um serviço em baixo deixa vermelho o run de outro serviço que foi publicado nesse momento (`tests-sistema/README.md`, "Limitações").

## 6.3 Artefactos: criação, versões e promoção

| Aspeto | Como é feito | Fonte |
| --- | --- | --- |
| Artefacto | Imagem Docker da etapa `final` do Dockerfile, uma por serviço (`metroisjustabus-<serviço>` no GHCR do repositório). Os serviços Python têm 3 etapas (`base`, `teste`, `final`); a Web App tem 4 (`base`, `teste`, `build` e `final`, com nginx) | `services/*/Dockerfile` |
| Etiquetas | `:<sha>` (o SHA completo do commit) e `:dev-latest`, publicadas só na `main` | `servico.yml` l.243–253 |
| Versão dentro da imagem | `--build-arg APP_COMMIT_SHA=<sha>`, que passa a variável de ambiente `APP_COMMIT_SHA` e é devolvida pelo `GET /version` (RNF-17) | `servico.yml` l.230; `services/core/Dockerfile` |
| Origem | Label `org.opencontainers.image.source` com o repositório | `servico.yml` l.231 |
| Imagem de testes | A etapa `teste` (com as dependências de dev e os testes) só existe no runner, com a etiqueta `metroisjustabus-<serviço>-testes:<sha>`, e é apagada no fim do job | `servico.yml` l.40, 91–95 e 214–217 |
| Promoção | A produção usa a mesma imagem, pela etiqueta do SHA. Nunca é construída na VM | `deploy/prod/README.md`, "Promover um serviço" |

**Rastreabilidade do commit à versão em produção.** Cada passo guarda o SHA do anterior:

1. **Commit** na `main` (SHA).
2. **Run** do `ci-cd-<serviço>.yml` com esse `headSha`; é o run que o gate 11 procura.
3. **Imagem** `metroisjustabus-<serviço>:<sha>` no GHCR.
4. **`/version`** do contentor a correr, em dev (verificado pelo smoke test e pelos testes de sistema, `SHA_ESPERADO`) e em produção (verificado pelo smoke test do `promover.sh`).
5. **Histórico** `historico-promocoes.jsonl` na VM de produção, com o `sha_anterior` e o `sha_novo` de cada promoção (6.4).

Para saber que versão está em produção, o `docker compose ps` na pasta fixa mostra a imagem de cada contentor, com o SHA. Fonte: `deploy/prod/README.md`, "Que SHAs estão em produção".

## 6.4 Deploy em desenvolvimento e em produção

### Desenvolvimento

O job `deploy-dev` corre o `deploy/dev/deploy.sh` no checkout do runner da metro-dev. Os 7 passos:

1. Guarda a imagem que está a correr, para o rollback.
2. Escreve o `.env` a partir dos segredos da pipeline, com `chmod 600`.
3. Garante o RabbitMQ (`up -d --no-build --wait rabbitmq`, sem o recriar se a configuração não mudou) e confirma que o utilizador `metro` entra com o segredo. Se falhar, sai antes de tocar no serviço.
4. Garante o Prometheus e o Grafana, só com o segredo `GRAFANA_ADMIN_PASSWORD`. Se falhar, só dá um aviso: a monitorização não está no caminho crítico.
5. Migra o esquema (Core e Bilhetes). Se falhar, o deploy para.
6. Descarrega a imagem do GHCR e recria só esse contentor (RNF-15).
7. Smoke test; se falhar, rollback.

Fonte: `deploy/dev/README.md`, "O que o `deploy.sh` faz". O `deploy.ps1` (Windows) não faz os passos 3 a 5 e não é usado na metro-dev.

### Produção

Há dois workflows, ambos só com `workflow_dispatch` e só para os três membros do grupo:

- **Arranque** (`arranque-prod.yml`): arranca ou volta a arrancar o ambiente completo com os 4 SHAs. Copia a configuração (compose, nginx, realm, esquema) para a pasta fixa da VM, escreve o `.env` com os segredos `PROD_*`, descarrega as imagens, sobe tudo à espera dos healthchecks e verifica pelo nginx os SHAs, o issuer do Keycloak e o `X-Correlation-ID`. Não faz rollback. Fonte: `deploy/prod/README.md`, "Primeiro arranque".
- **Promoção** (`promover-prod.yml` e `deploy/prod/promover.sh`): leva um serviço para uma versão nova. É a entrega contínua com aprovação manual (RNF-16, RNF-17): a aprovação é o próprio ato de lançar o workflow, que fica registado no GitHub e no resumo do job. Os 6 passos:
  1. quem lançou (`autorizar-prod.yml`);
  2. o SHA passou na pipeline (job em `ubuntu-latest`, fora da VM);
  3. na VM, antes de mexer em nada: a imagem existe no GHCR, a versão atual é lida e a imagem nova é descarregada;
  4. troca só a linha `<SERVIÇO>_IMAGE` do `.env` (cópia `600` trocada com `mv`, sem a mostrar) e recria só esse contentor (`up --no-deps`), à espera do healthcheck;
  5. smoke test pelo nginx (`/api/<serviço>/health` e `/version` com o SHA novo; na Web App, `/version` e `/`);
  6. rollback automático se o 4 ou o 5 falharem.

  Fonte: `deploy/prod/README.md`, "Promover um serviço".

Dois cuidados, documentados no mesmo README:

- **O arranque com SHAs antigos desfaz as promoções, sem aviso**, porque escreve as quatro linhas `*_IMAGE`. Corre-se sempre com os SHAs que o `docker compose ps` mostra. Fonte: "Primeiro arranque", aviso no fim.
- **A promoção só troca a imagem.** Quando uma versão nova precisa de variáveis novas no compose (o `RABBITMQ_URL` da #16 e da #59, as `KEYCLOAK_*` da #14 e da #24), corre-se primeiro o arranque com os SHAs em produção e só depois a promoção. Nestes casos o smoke test passa mesmo sem a variável, por isso a falta não se nota. Fonte: "Variáveis novas de um serviço".

### Histórico das promoções e métricas DORA

Cada promoção que chega ao passo 4 acrescenta uma linha a `historico-promocoes.jsonl`, na pasta fixa da VM, e a mesma linha vai para o resumo do job. As falhas dos passos 1 a 3 não tocam na produção e não entram no histórico. Fonte: `deploy/prod/README.md`, "Histórico das promoções (métricas DORA)".

O histórico, recolhido na metro-prod a 02/12 (3 linhas; em `quem` está sempre a conta de um membro do grupo):

| `data` (UTC) | `servico` | `sha_anterior` | `sha_novo` | `resultado` | `duracao_s` | O que foi |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 11:25:52 | core | `213bc02` | `c275c37` | `rollback` | 77 | Prova do rollback, com `simular_falha=true` (run 46257175517) |
| 2026-11-29 11:28:26 | core | `213bc02` | `c275c37` | `sucesso` | 10 | Prova da promoção (run 46257375715) |
| 2026-11-29 11:29:18 | core | `c275c37` | `213bc02` | `sucesso` | 10 | Volta à versão que estava antes das provas (run 46257443643) |

Fonte: `historico-promocoes.jsonl` da metro-prod; runs no comentário "Prova na metro-prod" do PR #41. O `rollback` das 11:25 foi provocado: o log do run 46257175517 tem `SIMULAR_FALHA: true` e "ATENÇÃO: falha do smoke test simulada (demonstração do rollback)" (`gh run view 46257175517 --log-failed | grep -i simul`). A quarta prova do PR #41, uma promoção com um SHA sem run (run 46257505243), foi recusada no job `verificar` e não está no histórico, porque não tocou na produção.

Com estas 3 linhas, as consultas do README dão o seguinte. **São uma prova do mecanismo, não métricas de entrega**: são só 3 promoções, todas do Core, todas no mesmo dia e todas de provas.

| Métrica DORA | Valor | Leitura |
| --- | --- | --- |
| Frequência de deploy | 2 promoções com sucesso, em 29/11 | Ambas de provas |
| Taxa de falha das alterações | 0 falhas reais em 2 promoções | O `rollback` foi provocado e não conta como falha de uma alteração |
| Tempo de recuperação | 77 s, do início da promoção ao fim do rollback automático | Medido na falha simulada: é o tempo do rollback, não de uma recuperação real |
| Lead time | Não calculado | Os SHAs foram escolhidos para a prova: o `c275c37` (28/11, 16:02 UTC) é mais antigo do que o `213bc02` (28/11, 17:11 UTC) que estava em produção (`git show -s --format=%cI <sha>`) |

[a completar pelo Diogo: promoções da versão final (linhas novas do `historico-promocoes.jsonl`) e as quatro métricas DORA calculadas com elas, com as consultas `jq` do `deploy/prod/README.md`]

[a completar pelo Diogo: primeiro deploy completo da versão final em produção (SHAs e data), depois da resposta do DEI]

## 6.5 Builds e deploys falhados: bloqueio e rollback

| Falha | O que acontece | Prova |
| --- | --- | --- |
| Lint ou testes falhados, ou cobertura abaixo de 70% | O job `testes` falha; não há imagem, deploy nem testes de sistema | Run 42059327731 (05/11, "Parte um teste de propósito para demonstrar o bloqueio do deploy"): `Lint e testes` falhou, imagem e deploy `skipped`. Run 46167096924 (28/11, branch `teste/34-cobertura-abaixo`, sem o teste do `main.jsx`): igual, na Web App |
| Migração falhada em dev | O deploy para antes de recriar o serviço; a versão anterior continua a correr | `deploy/dev/deploy.sh` l.237–248; casos 7 e 8 dos testes das migrações (PR #80). Nenhum run real falhou aqui |
| Smoke test falhado em dev | Rollback para a imagem anterior e job falhado (`exit 1`), com `::error::` e `::warning::Rollback concluído` | Run 42060285063 (05/11, workflow da M2) e run 46003334169 (27/11, Core), ambos com `--simular-falha`: o log mostra "O smoke test falhou…" e "Rollback concluído" |
| Testes de sistema falhados | O run do serviço fica vermelho. A versão nova já está em dev (não há rollback neste job) | `servico.yml` l.288–290; `tests-sistema/README.md`. Nenhum run real falhou aqui |
| SHA sem run com sucesso na `main` | O job `verificar` falha em `ubuntu-latest`; a produção não é tocada e não há linha no histórico | Run 46257505243 (29/11): `##[error]O SHA … não tem nenhum run com sucesso de ci-cd-core.yml na main.`; job `promover` `skipped` |
| Smoke test falhado em produção | O `promover.sh` repõe a linha anterior do `.env`, recria o contentor e repete o smoke test com o SHA anterior. O workflow falha sempre, e o histórico regista `rollback` (a versão anterior ficou saudável) ou `rollback_falhou` | Run 46257175517 (29/11, `simular_falha=true`): "Rollback concluído: core de novo na versão 213bc02…", linha `rollback` de 77 s no histórico |
| Promoção interrompida a meio | O histórico regista `erro`; confirma-se à mão a linha `<SERVIÇO>_IMAGE` e o contentor. Um `SIGKILL` não deixa linha | `deploy/prod/README.md`, "Histórico das promoções"; verificação local do PR #41 (SIGTERM a meio) |

Fonte das provas: `gh run view <id> --json jobs` e `gh run view <id> --log-failed | grep -i simul` (só as linhas com "simul", sem abrir o log inteiro).

Diferenças entre os dois rollbacks:

- Em dev, o rollback recria o contentor com a imagem anterior, mas não repete o smoke test (`deploy/dev/deploy.sh` l.269–279). Em produção repete-o com o SHA anterior.
- Nenhum dos dois desfaz migrações. Por isso, cada script novo tem de funcionar com a versão anterior do serviço (`deploy/dev/README.md`, "Acrescentar uma migração"; 7.4).
- Em ambos, o serviço fica uns segundos em baixo, porque o contentor é recriado com o mesmo nome. O blue-green, que evita isto, está preparado mas ainda não está ativo (7.2).

## 6.6 Números das execuções

Recolha a 02/12 com `gh run list --all -L 500 --json workflowName,conclusion,headBranch,createdAt,event,databaseId`, agrupada com `jq` por workflow, branch e resultado. São 203 execuções, entre 04/11 e 02/12.

| Workflow | Total | `main` | Outros branches | Sucesso | Falha |
| --- | --- | --- | --- | --- | --- |
| CI/CD Core | 61 | 32 | 29 | 60 | 1 |
| CI/CD Bilhetes | 50 | 26 | 24 | 50 | 0 |
| CI/CD Notificações | 40 | 20 | 20 | 40 | 0 |
| CI/CD Web App | 39 | 19 | 20 | 38 | 1 |
| CI/CD (workflow único da M2, substituído pelos quatro acima) | 6 | 6 | 0 | 4 | 2 |
| Arranque da produção | 2 | 2 | 0 | 2 | 0 |
| Promover para produção | 4 | 4 | 0 | 2 | 2 |
| Teste do runner | 1 | 1 | 0 | 1 | 0 |
| **Total** | **203** | **110** | **93** | **197** | **6** |

- **Nenhuma execução cancelada.** Desde a #75, a concurrency por serviço pode cancelar o run do meio quando há pushes seguidos no mesmo serviço (`tests-sistema/README.md`, "Concurrency"); até 02/12 isso não aconteceu.
- **As 6 falhas foram todas provocadas**, cada uma para provar um mecanismo da 6.5: 2 bloqueios por testes (05/11 e 28/11), 3 smoke tests simulados com rollback (05/11 e 27/11 em dev, 29/11 em produção) e 1 promoção recusada por SHA sem run (29/11).

A análise destes números (o que dizem e o que não dizem sobre a pipeline) fica na parte 8.
