# 6. Processo de CI/CDE/CD

> Responsável: Diogo. O enunciado pede: arquitetura da pipeline, gates de validação, criação e promoção de artefactos, deploy em dev e em produção, e mecanismos para lidar com builds ou deploys falhados.

Cada serviço tem a sua pipeline, e as quatro usam o mesmo workflow reutilizável (`servico.yml`). Um commit na `main` passa por 9 gates até ficar no ambiente de dev, e por mais 2 antes de tocar na produção, onde ainda há um smoke test com rollback automático. O artefacto é uma imagem no GHCR com a etiqueta do SHA do commit: a mesma imagem vai do dev para a produção, sem novo build, e o `/version` de cada serviço devolve esse SHA. À data de 02/12 (recolha anterior à ativação do blue-green), entre 04/11 e 02/12 houve 203 execuções e 6 falhas, todas provocadas de propósito para provar um mecanismo: 2 bloqueios por testes, 3 rollbacks por smoke test simulado e 1 promoção recusada (6.5, 6.6). Os números até 05/12 (312 execuções, 12 falhas, das quais 5 reais depois de 02/12) estão na 8.3. Depois da ativação, na noite de 02/12, os quatro serviços foram promovidos para a versão final (`d477bf2`) pelo blue-green, e o rollback automático e o manual foram provados no Core, já em produção (6.4).

## 6.1 Arquitetura da pipeline

O diagrama está em 2.3.4. Aqui fica o detalhe.

| Workflow | Gatilho | O que faz | Runner |
| --- | --- | --- | --- |
| `ci-cd-core.yml`, `ci-cd-bilhetes.yml`, `ci-cd-notificacoes.yml`, `ci-cd-web.yml` | `push` que altere a pasta do serviço, `deploy/dev/**`, o próprio workflow ou o `servico.yml`; `workflow_dispatch` com `simular_falha_smoke_test` | Chama o `servico.yml` com os inputs do serviço | — |
| `servico.yml` (`workflow_call`) | Chamado pelos quatro acima | 4 jobs: `testes` → `imagem` → `deploy-dev` → `testes-sistema` | `[self-hosted, dev]` |
| `arranque-prod.yml` | Só `workflow_dispatch` | Arranque do ambiente de produção completo, com os 4 SHAs | `[self-hosted, prod]` |
| `promover-prod.yml` | Só `workflow_dispatch` (`servico`, `sha`, `simular_falha`) | Promoção de um serviço para produção (troca blue-green) | `ubuntu-latest` (verificação) e `[self-hosted, prod]` |
| `rollback-prod.yml` | Só `workflow_dispatch` (`servico`) | Rollback manual de um serviço para a outra cor (`bluegreen.sh --rollback`) | `[self-hosted, prod]` |
| `autorizar-prod.yml` (`workflow_call`) | Chamado pelos três de produção | Confirma que quem lançou é um dos três membros do grupo | `ubuntu-latest`, sem segredos |

Fonte: `.github/workflows/`.

- **Um serviço, uma pipeline (RNF-15).** Os `paths` fazem com que um commit só no Bilhetes não teste nem implante o Core. Um commit em `deploy/dev/**` ou no `servico.yml` dispara os quatro. O `scripts/verificar-copias.sh` está nos `paths` dos três serviços Python, porque compara ficheiros que eles partilham. Fonte: `on.push.paths` de cada `ci-cd-<serviço>.yml`.
- **O que muda por serviço são só os inputs.** A Web App passa `comando_lint: npm run lint` e `comando_testes: npm run test:cobertura`; os serviços Python usam os valores por omissão (`ruff check .` e `pytest … --cov-fail-under=70`). O Core, o Bilhetes e as Notificações passam ainda `init_db_testes`, `imagem_postgres_testes` e `imagem_rabbitmq_testes`, para os testes de integração. Fonte: `servico.yml`, `inputs`; `ci-cd-core.yml`, `ci-cd-web.yml`.
- **Os jobs de dev só correm em dois casos.** Em qualquer branch correm os testes e o build da imagem. Só na `main` a imagem é publicada e correm o deploy e os testes de sistema (`if: github.ref == 'refs/heads/main'`). Fonte: `servico.yml`, jobs `imagem`, `deploy-dev` e `testes-sistema`.
- **Runners self-hosted nas VMs do DEI.** Os jobs que precisam do Docker do ambiente correm no runner da VM (`[self-hosted, dev]` ou `[self-hosted, prod]`). A autorização e a verificação do SHA correm em `ubuntu-latest`: se falharem, a VM de produção não chega a ser usada. Fonte: `runs-on` em `servico.yml`, `promover-prod.yml`, `rollback-prod.yml` e `autorizar-prod.yml`.
- **Concurrency.** Cada `ci-cd-<serviço>.yml` tem o grupo `ci-cd-<serviço>`, sem cancelar o run em curso: o deploy e os testes de sistema de um run não se cruzam com os de outro run do mesmo serviço. Serviços diferentes podem correr em paralelo. O arranque, a promoção e o rollback manual partilham o grupo `producao`: nunca há duas operações em produção ao mesmo tempo. Fonte: `concurrency` nos workflows; `tests-sistema/README.md`, "Concurrency".

## 6.2 Gates de validação

Um gate falhado faz falhar o job, e os jobs seguintes (`needs`) não correm.

| # | Gate | Job | O que bloqueia | Fonte |
| --- | --- | --- | --- | --- |
| 1 | Cópias partilhadas iguais (`verificar-copias.sh`) | `testes` | Um ficheiro partilhado (autenticação, logs, métricas, outbox) alterado só num serviço | `servico.yml`, passo "Cópias partilhadas iguais"; PR #62 |
| 2 | Configuração do Prometheus (`promtool check config`, `check rules`, `test rules`) | `testes` | Uma configuração ou regra de alerta inválida, ou uma regra que não passa nos 4 casos de teste (o `deploy.sh` de qualquer serviço aplica esta configuração) | `servico.yml` l.67–79; PR #78 |
| 3 | Migrações do esquema (`testes-migracoes/testar.sh`, 12 casos; eram 10 na #76 e passaram a 12 com as Notificações, #99) | `testes` (Core, Bilhetes e Notificações) | Uma alteração ao `migrar.sh` que reaplica scripts, aceita um script editado ou deixa uma migração a meio | `servico.yml` l.85–89; PR #80 |
| 4 | Lint (`ruff check .` ou `npm run lint`) | `testes` | Erros de lint | `servico.yml`, passo "Lint" |
| 5 | Testes, com cobertura mínima de 70% (RNF-18) | `testes` | Um teste falhado, ou cobertura abaixo de 70%. No Core e no Bilhetes inclui os testes de integração contra um PostgreSQL e um RabbitMQ descartáveis, criados no job e sempre removidos no fim. A percentagem vai para o resumo do job, também quando falha | `servico.yml` l.100–212 |
| 6 | Build da imagem final | `imagem` | Uma imagem que não se constrói (também nos branches) | `servico.yml` l.227–233 |
| 7 | Migração no deploy (Core, Bilhetes e Notificações) | `deploy-dev` | Uma migração que falha na base de dev: o deploy para antes de recriar o serviço | `deploy/dev/deploy.sh` l.237–248 |
| 8 | Smoke test em dev (`/health` e `/version` com o SHA) | `deploy-dev` | Uma versão que não arranca ou não responde: rollback para a anterior e job falhado | `deploy/dev/deploy.sh` l.84–109 e 257–279 |
| 9 | Testes de sistema (47 testes, só leitura, sem login) | `testes-sistema` | O ambiente de dev inteiro: `/health` dos quatro serviços, `/version` com o SHA do run, consultas públicas, SPA e `/config.json`, 401 nas rotas protegidas | `servico.yml` l.291–321; `tests-sistema/README.md`; PR #79 |
| 10 | Quem lançou é um dos três membros do grupo | `autorizar` (produção) | Uma conta de fora do grupo, antes de qualquer segredo ser usado | `autorizar-prod.yml` |
| 11 | O SHA tem um run com sucesso de `ci-cd-<serviço>.yml` na `main` | `verificar` (promoção) | Um SHA que não passou pelos gates 1 a 9 (um run com o smoke test simulado acaba em falha e não conta) | `promover-prod.yml` l.44–69 |

Na própria produção, o `bluegreen.sh` verifica ainda a versão nova pela rede interna, antes de ela receber tráfego, e depois da troca pelo nginx da frente, com rollback automático (6.4, 6.5).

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
4. **`/version`** do contentor a correr, em dev (verificado pelo smoke test e pelos testes de sistema, `SHA_ESPERADO`) e em produção (verificado pelo `bluegreen.sh`, pela rede interna e pelo nginx da frente).
5. **Histórico** `historico-promocoes.jsonl` na VM de produção, com o `sha_anterior` e o `sha_novo` de cada promoção (6.4).

Para saber que versão está em produção, o `docker compose ps` na pasta fixa (com o `docker-compose.cores.yml`) mostra a imagem da cor ativa de cada serviço, com o SHA. Fonte: `deploy/prod/README.md`, "Que SHAs estão em produção".

## 6.4 Deploy em desenvolvimento e em produção

### Desenvolvimento

O job `deploy-dev` corre o `deploy/dev/deploy.sh` no checkout do runner da metro-dev. Os 7 passos:

1. Guarda a imagem que está a correr, para o rollback.
2. Escreve o `.env` a partir dos segredos da pipeline, com `chmod 600`.
3. Garante o RabbitMQ (`up -d --no-build --wait rabbitmq`, sem o recriar se a configuração não mudou) e confirma que o utilizador `metro` entra com o segredo. Se falhar, sai antes de tocar no serviço.
4. Garante o Prometheus e o Grafana, só com o segredo `GRAFANA_ADMIN_PASSWORD`. Se falhar, só dá um aviso: a monitorização não está no caminho crítico.
5. Migra o esquema (Core, Bilhetes e Notificações). Se falhar, o deploy para.
6. Descarrega a imagem do GHCR e recria só esse contentor (RNF-15).
7. Smoke test; se falhar, rollback.

Fonte: `deploy/dev/README.md`, "O que o `deploy.sh` faz". O `deploy.ps1` (Windows) não faz os passos 3 a 5 e não é usado na metro-dev.

### Produção

Há três workflows, todos só com `workflow_dispatch` e só para os três membros do grupo:

- **Arranque** (`arranque-prod.yml`, `deploy/prod/arrancar.sh`): arranca ou volta a arrancar o ambiente completo com os 4 SHAs. Copia a configuração (compose, nginx, realm, esquema) para a pasta fixa da VM, escreve o `.env` com os segredos `PROD_*` e as linhas das cores, sobe a infraestrutura, aplica as migrações do Core, do Bilhetes e das Notificações, sobe as cores ativas e verifica pelo nginx os SHAs, o issuer do Keycloak e o `X-Correlation-ID`. Na ativação do blue-green, faz antes as cópias de segurança (7.4). Não faz rollback de versões. Fonte: `deploy/prod/README.md`, "Primeiro arranque"; `deploy/prod/BLUEGREEN.md`, "Arranque e ativação".
- **Promoção** (`promover-prod.yml` e `deploy/prod/bluegreen.sh`, desde 02/12): leva um serviço para uma versão nova por uma troca blue-green (7.2). É a entrega contínua com aprovação manual (RNF-16, RNF-17): a aprovação é o próprio ato de lançar o workflow, que fica registado no GitHub e no resumo do job. Os passos:
  1. quem lançou (`autorizar-prod.yml`);
  2. o SHA passou na pipeline (job em `ubuntu-latest`, fora da VM);
  3. no Core, no Bilhetes e nas Notificações, o `preparar-migracoes.sh` extrai o `migrar.sh` e os scripts do esquema do SHA promovido (um SHA anterior à #76 é recusado);
  4. na VM: trinco, imagem confirmada no GHCR e migrações; se algo falhar aqui, nada muda;
  5. a versão nova sobe na cor inativa (só a linha `<SERVIÇO>_<COR>_IMAGE` do `.env` muda, numa cópia `600` trocada com `mv`, sem a mostrar);
  6. verificação pela rede interna (health e `/version` com o SHA), antes de receber tráfego; se falhar, o nginx não muda (`falhou_antes_da_troca`);
  7. troca (`ativas.conf` novo, `nginx -t` e reload), verificação pelo nginx da frente e 30 s de observação; qualquer falha dá rollback automático para a cor anterior, que ainda está a correr;
  8. com sucesso, a cor anterior é parada (o contentor fica, para o rollback manual).

  Fonte: `deploy/prod/README.md`, "Promover um serviço"; `deploy/prod/BLUEGREEN.md`, "Troca de versão".
- **Rollback manual** (`rollback-prod.yml`, só o input `servico`): `bluegreen.sh --rollback` volta à outra cor, com a versão que ela tem, sem SHA e sem migrações, com as mesmas verificações. Fonte: `deploy/prod/BLUEGREEN.md`, "Rollback".

Até 02/12, a promoção era o `deploy/prod/promover.sh`: trocava a linha `<SERVIÇO>_IMAGE` do `.env`, recriava o contentor com o mesmo nome e fazia um smoke test pelo nginx, com rollback automático. Foi removido com a ativação e fica na etiqueta `prod-antes-ativacao`, para a reversão. Fonte: `deploy/prod/BLUEGREEN.md`, "Estado"; PR #84.

Dois cuidados, documentados no mesmo README:

- **O arranque com SHAs antigos desfaz as promoções, sem aviso**, porque escreve a linha da cor ativa de cada serviço com o SHA que recebe. Corre-se sempre com os SHAs que o `docker compose ps` mostra. Fonte: "Primeiro arranque", aviso no fim.
- **A promoção só troca a imagem.** Quando uma versão nova precisa de variáveis novas no compose (o `RABBITMQ_URL` da #16 e da #59, as `KEYCLOAK_*` da #14 e da #24), corre-se primeiro o arranque com os SHAs em produção e só depois a promoção. Nestes casos o smoke test passa mesmo sem a variável, por isso a falta não se nota. Fonte: "Variáveis novas de um serviço".

### Histórico das promoções e métricas DORA

Cada troca e cada rollback que chegam a mudar alguma coisa acrescentam uma linha a `historico-promocoes.jsonl`, na pasta fixa da VM, e a mesma linha vai para o resumo do job. As falhas antes disso (autorização, SHA, imagem, migrações) não tocam na produção e não entram no histórico. Desde o blue-green, cada linha tem ainda `acao` (`troca` ou `rollback_manual`), `cor_anterior` e `cor_nova`. Fonte: `deploy/prod/README.md`, "Histórico das promoções (métricas DORA)"; `deploy/prod/BLUEGREEN.md`, "Histórico".

Em `quem` está sempre a conta de um membro do grupo. O histórico inteiro tem 16 registos à data de 05/12 (3 de 29/11, 7 de 02/12 e 6 de 05/12); as tabelas abaixo são o retrato de 02/12 (3 + 7 linhas), e as 6 promoções de 05/12 estão na 7.6.1 e na 8.3. As linhas de antes da ativação (29/11, `promover.sh`):

| `data` (UTC) | `servico` | `sha_anterior` | `sha_novo` | `resultado` | `duracao_s` | O que foi |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 11:25:52 | core | `213bc02` | `c275c37` | `rollback` | 77 | Prova do rollback, com `simular_falha=true` (run 46257175517) |
| 2026-11-29 11:28:26 | core | `213bc02` | `c275c37` | `sucesso` | 10 | Prova da promoção (run 46257375715) |
| 2026-11-29 11:29:18 | core | `c275c37` | `213bc02` | `sucesso` | 10 | Volta à versão que estava antes das provas (run 46257443643) |

Fonte: `historico-promocoes.jsonl` da metro-prod; runs no comentário "Prova na metro-prod" do PR #41. O `rollback` das 11:25 foi provocado: o log do run 46257175517 tem `SIMULAR_FALHA: true` e "ATENÇÃO: falha do smoke test simulada (demonstração do rollback)" (`gh run view 46257175517 --log-failed | grep -i simul`). A quarta prova do PR #41, uma promoção com um SHA sem run (run 46257505243), foi recusada no job `verificar` e não está no histórico, porque não tocou na produção.

Nestas promoções de prova não se calculou o lead time: os SHAs foram escolhidos para a prova, e o `c275c37` (28/11, 16:02 UTC) é mais antigo do que o `213bc02` (28/11, 17:11 UTC) que estava em produção (`git show -s --format=%cI <sha>`).

As linhas novas, depois da ativação (02/12, blue-green; SHAs `213bc02` e `00b1b04` → `d477bf2`):

| `data` (UTC) | `servico` | `acao` | Cores | `resultado` | `duracao_s` | Run | O que foi |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-02 22:43:49 | web | `troca` | blue → green | `sucesso` | 51 | 46987815214 | Promoção para a versão final (`00b1b04` → `d477bf2`) |
| 2026-12-02 22:45:16 | notificacoes | `troca` | blue → green | `sucesso` | 47 | 46988054072 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:46:51 | bilhetes | `troca` | blue → green | `sucesso` | 47 | 46988314582 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:49:12 | core | `troca` | blue → green | `rollback` | 83 | 46988695833 | Prova do rollback automático, com `simular_falha=true` (run vermelho de propósito) |
| 2026-12-02 22:51:19 | core | `troca` | blue → green | `sucesso` | 45 | 46989043776 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:52:42 | core | `rollback_manual` | green → blue | `sucesso` | 42 | 46989290501 | Prova do rollback manual (`rollback-prod.yml`): de volta ao `213bc02` |
| 2026-12-02 22:54:21 | core | `troca` | blue → green | `sucesso` | 45 | 46989531076 | Promoção final (`213bc02` → `d477bf2`) |

Fonte: `historico-promocoes.jsonl` da metro-prod, recolhido a 02/12; resultado e hora de cada run com `gh run view <id> --json conclusion,createdAt`. Os 6 runs de promoção acabaram em `success`, exceto o 46988695833 (`failure`, a falha simulada). O rollback manual é o workflow "Rollback da produção".

Com as consultas `jq` do README sobre o histórico inteiro (as 3 linhas de 29/11 e estas 7), as métricas DORA são as seguintes. **Leitura com cuidado:** são as promoções da versão final, todas na mesma noite, e as do Core incluem provas.

| Métrica DORA | Valor | Leitura |
| --- | --- | --- |
| Frequência de deploy | 2 promoções com sucesso em 29/11 e 5 em 02/12 | As de 29/11 são provas. As de 02/12 são os 4 serviços, e o Core conta duas vezes, porque a primeira promoção foi desfeita pelo rollback manual de prova. A consulta não conta o `rollback_manual` |
| Taxa de falha das alterações | A consulta dá 2 trocas sem sucesso em 9. Falhas reais: 0 em 7 | Os 2 `rollback` (29/11 e 02/12) foram provocados com `simular_falha` e não contam como falhas de uma alteração |
| Tempo de recuperação | 83 s com o rollback automático (do início da promoção ao fim do rollback, com os 30 s de observação); 42 s com o rollback manual | Medido nas provas: é o tempo do mecanismo, não de uma recuperação real. Em 29/11, sem blue-green, o rollback automático levou 77 s |
| Lead time | Do commit do `d477bf2` (2026-12-02T14:12:54Z, `git show -s --format=%cI d477bf2`) ao início da promoção: web 8 h 30 min 55 s, notificações 8 h 32 min 22 s, bilhetes 8 h 33 min 57 s, core 8 h 38 min 25 s (a promoção final às 22:54:21, 8 h 41 min 27 s) | Quase todo este tempo é espera pela ativação. O `d477bf2` é o último run verde das quatro pipelines na `main` (`gh run list --workflow ci-cd-<serviço>.yml --branch main`). Esperou pelo merge da ativação (PR #84, 19:39 UTC) e pelo arranque de ativação (22:38 UTC). As promoções vieram logo a seguir. Não é um lead time típico |

### Primeiro deploy completo da versão final

1. **Ativação** (run 46987008457, "Arranque da produção", 02/12, 22:38 UTC, sucesso), com os SHAs que estavam em produção: core, bilhetes e notificações `213bc02`, web `00b1b04`. O detalhe está na 7.2 e na 7.4.
2. **Promoção dos quatro serviços** para `d477bf2`, pela tabela acima, entre as 22:43 e as 22:55 UTC.

Estado final, verificado na metro-prod a 02/12: os 4 serviços em `d477bf2`, todos na cor green. O `/config.json` da Web App aponta o Keycloak para `/auth`. A 02/12 o login ainda estava indisponível, porque o `keycloak-js` só funciona em contexto seguro; desde 05/12 há HTTPS na produção (7.6.1), a 443, com a 80 a redirecionar, e o Core e a Web App foram promovidos nesse dia para `47237e2` (7.6.1).

## 6.5 Builds e deploys falhados: bloqueio e rollback

| Falha | O que acontece | Prova |
| --- | --- | --- |
| Lint ou testes falhados, ou cobertura abaixo de 70% | O job `testes` falha; não há imagem, deploy nem testes de sistema | Run 42059327731 (05/11, "Parte um teste de propósito para demonstrar o bloqueio do deploy"): `Lint e testes` falhou, imagem e deploy `skipped`. Run 46167096924 (28/11, branch `teste/34-cobertura-abaixo`, sem o teste do `main.jsx`): igual, na Web App |
| Migração falhada em dev | O deploy para antes de recriar o serviço; a versão anterior continua a correr | `deploy/dev/deploy.sh` l.237–248; casos 7 e 8 dos testes das migrações (PR #80). Nenhum run real falhou aqui |
| Smoke test falhado em dev | Rollback para a imagem anterior e job falhado (`exit 1`), com `::error::` e `::warning::Rollback concluído` | Run 42060285063 (05/11, workflow da M2) e run 46003334169 (27/11, Core), ambos com `--simular-falha`: o log mostra "O smoke test falhou…" e "Rollback concluído" |
| Testes de sistema falhados | O run do serviço fica vermelho. A versão nova já está em dev (não há rollback neste job) | `servico.yml` l.288–290; `tests-sistema/README.md`. Nenhum run real falhou aqui |
| SHA sem run com sucesso na `main` | O job `verificar` falha em `ubuntu-latest`; a produção não é tocada e não há linha no histórico | Run 46257505243 (29/11): `##[error]O SHA … não tem nenhum run com sucesso de ci-cd-core.yml na main.`; job `promover` `skipped` |
| Versão nova falhada na verificação interna (produção) | A cor nova é parada, a linha do `.env` é reposta e o nginx não muda: o tráfego nunca lá chegou. Histórico `falhou_antes_da_troca` | `deploy/prod/BLUEGREEN.md`, "Troca de versão", passo 5; caso b1 da prova fora de produção (7.2). Nenhum run real falhou aqui |
| Verificação falhada depois da troca (produção) | Rollback automático para a cor anterior, que ainda está a correr. O workflow falha sempre, e o histórico regista `rollback` (a versão anterior voltou a servir) ou `rollback_falhou` | Run 46988695833 (02/12, `simular_falha=true`): linha `rollback` de 83 s, green → blue. Antes da ativação, com o `promover.sh`: run 46257175517 (29/11), "Rollback concluído: core de novo na versão 213bc02…", 77 s |
| Versão em produção com um problema que as verificações não apanham | Rollback manual pelo `rollback-prod.yml`, para a outra cor | Run 46989290501 (02/12): linha `rollback_manual` de 42 s, green → blue |
| Promoção interrompida a meio | O histórico regista `erro`; confirma-se à mão o `nginx/cores/ativas.conf`, as linhas `<SERVIÇO>_*_IMAGE` e os contentores das duas cores. Um `SIGKILL` não deixa linha | `deploy/prod/README.md`, "Histórico das promoções"; verificação local do PR #41 (SIGTERM a meio, com o `promover.sh`) |

Fonte das provas: `gh run view <id> --json jobs` e `gh run view <id> --log-failed | grep -i simul` (só as linhas com "simul", sem abrir o log inteiro).

Diferenças entre os dois rollbacks:

- Em dev, o rollback recria o contentor com a imagem anterior, mas não repete o smoke test (`deploy/dev/deploy.sh` l.269–279). Em produção, a cor anterior ainda está a correr: o nginx volta para ela e a versão é verificada pelo nginx da frente.
- Nenhum dos dois desfaz migrações. Por isso, cada script novo tem de funcionar com a versão anterior do serviço (`deploy/dev/README.md`, "Acrescentar uma migração"; 7.4).
- Em dev, o serviço fica uns segundos em baixo, porque o contentor é recriado com o mesmo nome. Em produção, o blue-green evita isto desde 02/12 (7.2).

## 6.6 Números das execuções

Recolha a 02/12 (os números desta secção são desse dia; os de 05/12, com mais 5 falhas reais, estão na 8.3) com `gh run list --all -L 500 --json workflowName,conclusion,headBranch,createdAt,event,databaseId`, agrupada com `jq` por workflow, branch e resultado. São 203 execuções, entre 04/11 e 02/12. A recolha é anterior à ativação do blue-green. Os 8 runs de produção dessa noite (1 arranque, 6 promoções, das quais 1 falha provocada, e 1 rollback manual) estão na 6.4 e não entram na tabela.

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
