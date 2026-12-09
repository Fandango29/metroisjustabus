# 6. Processo de CI/CDE/CD

> Responsável: Diogo. O enunciado pede: arquitetura da pipeline, gates de validação, criação e promoção de artefactos, deploy em dev e em produção, e mecanismos para lidar com builds ou deploys falhados.

Um commit na `main` passa por 9 gates até ao ambiente de dev e por mais 2 antes de tocar na produção, onde há ainda um smoke test com rollback automático. A mesma imagem do GHCR, com a etiqueta do SHA, vai do dev para a produção sem novo build, e o `/version` devolve esse SHA. Entre 04/11 e 02/12 (antes da ativação do blue-green) houve 203 execuções e 6 falhas, todas provocadas: 2 bloqueios por testes, 3 rollbacks por smoke test simulado e 1 promoção recusada (6.5, 6.6). Os números até 05/12 (312 execuções, 12 falhas, das quais 5 reais depois de 02/12) estão na 8.3.

## 6.1 Arquitetura da pipeline

Diagrama em 2.3.4; ficheiros em `.github/workflows/`.

| Workflow | Gatilho | O que faz | Runner |
| --- | --- | --- | --- |
| `ci-cd-core.yml`, `ci-cd-bilhetes.yml`, `ci-cd-notificacoes.yml`, `ci-cd-web.yml` | `push` que altere a pasta do serviço, `deploy/dev/**`, o próprio workflow ou o `servico.yml`; `workflow_dispatch` com `simular_falha_smoke_test` | Chama o `servico.yml` com os inputs do serviço | — |
| `servico.yml` (`workflow_call`) | Chamado pelos quatro acima | 4 jobs: `testes` → `imagem` → `deploy-dev` → `testes-sistema` | `[self-hosted, dev]` |
| `arranque-prod.yml` | Só `workflow_dispatch` | Arranque do ambiente de produção completo, com os 4 SHAs | `[self-hosted, prod]` |
| `promover-prod.yml` | Só `workflow_dispatch` (`servico`, `sha`, `simular_falha`) | Promoção de um serviço para produção (troca blue-green) | `ubuntu-latest` (verificação) e `[self-hosted, prod]` |
| `rollback-prod.yml` | Só `workflow_dispatch` (`servico`) | Rollback manual de um serviço para a outra cor (`bluegreen.sh --rollback`) | `[self-hosted, prod]` |
| `autorizar-prod.yml` (`workflow_call`) | Chamado pelos três de produção | Confirma que quem lançou é um dos três membros do grupo | `ubuntu-latest`, sem segredos |


- **Um serviço, uma pipeline (RNF-15).** Os `paths` fazem com que um commit no Bilhetes não teste nem implante o Core; um commit em `deploy/dev/**` ou no `servico.yml` dispara os quatro.
- **Só mudam os inputs** (`comando_lint`, `comando_testes` e, nos serviços Python, as imagens para a integração).
- **Em qualquer branch** correm testes e build; só na `main` há publicação, deploy e testes de sistema.
- **Runners self-hosted nas VMs do DEI** para o que precisa do Docker do ambiente; a autorização e a verificação do SHA correm em `ubuntu-latest`, sem usar a VM de produção.
- **Concurrency** por serviço, sem cancelar o run em curso; arranque, promoção e rollback partilham o grupo `producao`.

## 6.2 Gates de validação

Um gate falhado faz falhar o job, e os seguintes (`needs`) não correm. Fonte: `.github/workflows/servico.yml`, `deploy/dev/deploy.sh` e `promover-prod.yml`.

| # | Gate | Job | O que bloqueia |
| --- | --- | --- | --- |
| 1 | Cópias partilhadas iguais (`verificar-copias.sh`) | `testes` | Um ficheiro partilhado alterado só num serviço (PR #62) |
| 2 | Prometheus (`promtool check config`, `check rules`, `test rules`) | `testes` | Configuração ou regra de alerta inválida, ou que não passa nos 4 casos de teste (PR #78) |
| 3 | Migrações do esquema (`testar.sh`, 12 casos; eram 10 na #76, mais 2 com as Notificações, #99) | `testes` (Core, Bilhetes, Notificações) | Um `migrar.sh` que reaplica scripts, aceita um script editado ou deixa uma migração a meio (PR #80) |
| 4 | Lint (`ruff check .` ou `npm run lint`) | `testes` | Erros de lint |
| 5 | Testes, com cobertura mínima de 70% (RNF-18) | `testes` | Um teste falhado ou cobertura abaixo de 70%. No Core e no Bilhetes inclui a integração com PostgreSQL e RabbitMQ descartáveis |
| 6 | Build da imagem final | `imagem` | Uma imagem que não se constrói (também nos branches) |
| 7 | Migração no deploy (Core, Bilhetes, Notificações) | `deploy-dev` | Uma migração que falha: o deploy para antes de recriar o serviço |
| 8 | Smoke test em dev (`/health` e `/version` com o SHA) | `deploy-dev` | Uma versão que não arranca: rollback e job falhado |
| 9 | Testes de sistema (47 testes, só leitura, sem login) | `testes-sistema` | O ambiente de dev inteiro: `/health`, `/version` com o SHA do run, consultas públicas, SPA, `/config.json`, 401 nas rotas protegidas (PR #79) |
| 10 | Quem lançou é um dos três membros do grupo | `autorizar` (produção) | Uma conta de fora do grupo, antes de qualquer segredo |
| 11 | O SHA tem um run com sucesso de `ci-cd-<serviço>.yml` na `main` | `verificar` (promoção) | Um SHA que não passou pelos gates 1 a 9 (um run com smoke test simulado falha e não conta) |

Em produção, o `bluegreen.sh` verifica ainda a versão nova antes e depois da troca, com rollback automático (6.4, 6.5). O gate 9 depende dos quatro serviços juntos: um serviço em baixo deixa vermelho o run de outro publicado nesse momento.

## 6.3 Artefactos: criação, versões e promoção

Fonte: `.github/workflows/servico.yml` e os Dockerfiles.

| Aspeto | Como é feito |
| --- | --- |
| Artefacto | Imagem da etapa `final`, uma por serviço (`metroisjustabus-<serviço>` no GHCR). Python: 3 etapas (`base`, `teste`, `final`); Web App: 4 (mais `build`, com nginx) |
| Etiquetas | `:<sha>` (completo) e `:dev-latest`, só na `main` |
| Versão dentro da imagem | `APP_COMMIT_SHA`, devolvido pelo `GET /version` (RNF-17); label `org.opencontainers.image.source` |
| Imagem de testes | A etapa `teste` só existe no runner e é apagada no fim do job |
| Promoção | A produção usa a mesma imagem, pela etiqueta do SHA; nunca é construída na VM |

**Rastreabilidade do commit à produção:** commit na `main` → run com esse `headSha` (o que o gate 11 procura) → imagem `metroisjustabus-<serviço>:<sha>` → `/version` em dev e em produção → `historico-promocoes.jsonl` (`sha_anterior` e `sha_novo`). O `docker compose ps` na pasta fixa mostra o SHA da cor ativa de cada serviço (`deploy/prod/README.md`).

## 6.4 Deploy em desenvolvimento e em produção

### Desenvolvimento

O job `deploy-dev` corre o `deploy/dev/deploy.sh` na metro-dev: guarda a imagem atual (para o rollback), escreve o `.env`, garante o RabbitMQ (sai sem tocar no serviço se falhar) e o Prometheus e o Grafana (só avisa), migra o esquema (se falhar, para), recria só esse contentor (RNF-15) e faz o smoke test, com rollback. O `deploy.ps1` (Windows) não faz o RabbitMQ, o Prometheus, o Grafana nem as migrações e não é usado na metro-dev. Passos em `deploy/dev/README.md`.

### Produção

Três workflows, todos só com `workflow_dispatch` e para os três membros do grupo (detalhes em `deploy/prod/README.md` e `BLUEGREEN.md`):

- **Arranque** (`arranque-prod.yml`, `arrancar.sh`): o ambiente completo com os 4 SHAs. Copia a configuração para a VM, escreve o `.env`, sobe a infraestrutura, migra, sobe as cores ativas e verifica pelo nginx. Na ativação do blue-green faz antes as cópias de segurança (7.4). Não faz rollback de versões.
- **Promoção** (`promover-prod.yml` e `bluegreen.sh`, desde 02/12): um serviço, por troca blue-green (RNF-16, RNF-17); a aprovação manual é o próprio ato de lançar o workflow. Verifica quem lançou e o run verde do SHA, extrai as migrações desse SHA (recusa um SHA anterior à #76), fecha o trinco, confirma a imagem no GHCR, migra, sobe a cor inativa, verifica-a pela rede interna (se falhar, `falhou_antes_da_troca`), troca no nginx e observa 30 s, com rollback automático; só então para a cor anterior (7.2).
- **Rollback manual** (`rollback-prod.yml`, só o input `servico`): volta à outra cor, sem SHA nem migrações.

Até 02/12, a promoção era o `promover.sh` (recriava o contentor, com smoke test e rollback), que fica na etiqueta `prod-antes-ativacao` para a reversão.

Dois cuidados:

- **O arranque com SHAs antigos desfaz as promoções, sem aviso**: corre-se sempre com os SHAs que o `docker compose ps` mostra.
- **A promoção só troca a imagem.** Quando uma versão precisa de variáveis novas (o `RABBITMQ_URL` da #16 e da #59, as `KEYCLOAK_*` da #14 e da #24), corre-se primeiro o arranque com os SHAs em produção; o smoke test passa mesmo sem a variável, por isso a falta não se nota.

### Histórico das promoções e métricas DORA

Cada troca ou rollback que mude alguma coisa acrescenta uma linha a `historico-promocoes.jsonl` (na VM e no resumo do job); desde o blue-green com `acao`, `cor_anterior` e `cor_nova` (`deploy/prod/README.md`). Falhas antes disso não entram. Há 16 registos a 05/12 (3 de 29/11, 7 de 02/12 e 6 de 05/12); as tabelas abaixo são o retrato de 02/12, e as de 05/12 estão na 7.6.1 e na 8.3. Antes da ativação (29/11, `promover.sh`):

| `data` (UTC) | `servico` | `sha_anterior` | `sha_novo` | `resultado` | `duracao_s` | O que foi |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-29 11:25:52 | core | `213bc02` | `c275c37` | `rollback` | 77 | Prova do rollback, com `simular_falha=true` (run 46257175517) |
| 2026-11-29 11:28:26 | core | `213bc02` | `c275c37` | `sucesso` | 10 | Prova da promoção (run 46257375715) |
| 2026-11-29 11:29:18 | core | `c275c37` | `213bc02` | `sucesso` | 10 | Volta à versão que estava antes das provas (run 46257443643) |

O `rollback` das 11:25 foi provocado (`SIMULAR_FALHA: true` no log do run 46257175517). A quarta prova do PR #41, um SHA sem run (run 46257505243), foi recusada no job `verificar` e não está no histórico. Nestas provas não se calculou o lead time: o `c275c37` (28/11, 16:02 UTC) é mais antigo do que o `213bc02` (28/11, 17:11 UTC) que estava em produção.

Depois da ativação (02/12; SHAs `213bc02` e `00b1b04` → `d477bf2`):

| `data` (UTC) | `servico` | `acao` | Cores | `resultado` | `duracao_s` | Run | O que foi |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-02 22:43:49 | web | `troca` | blue → green | `sucesso` | 51 | 46987815214 | Promoção para a versão final (`00b1b04` → `d477bf2`) |
| 2026-12-02 22:45:16 | notificacoes | `troca` | blue → green | `sucesso` | 47 | 46988054072 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:46:51 | bilhetes | `troca` | blue → green | `sucesso` | 47 | 46988314582 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:49:12 | core | `troca` | blue → green | `rollback` | 83 | 46988695833 | Prova do rollback automático, com `simular_falha=true` (run vermelho de propósito) |
| 2026-12-02 22:51:19 | core | `troca` | blue → green | `sucesso` | 45 | 46989043776 | Promoção para a versão final (`213bc02` → `d477bf2`) |
| 2026-12-02 22:52:42 | core | `rollback_manual` | green → blue | `sucesso` | 42 | 46989290501 | Prova do rollback manual (`rollback-prod.yml`): de volta ao `213bc02` |
| 2026-12-02 22:54:21 | core | `troca` | blue → green | `sucesso` | 45 | 46989531076 | Promoção final (`213bc02` → `d477bf2`) |

Os 6 runs de promoção acabaram em `success`, exceto o 46988695833 (`failure`, a falha simulada). Métricas DORA sobre o histórico inteiro (as 3 linhas de 29/11 e estas 7). **Leitura com cuidado:** são promoções da versão final, na mesma noite, e as do Core incluem provas.

| Métrica DORA | Valor | Leitura |
| --- | --- | --- |
| Frequência de deploy | 2 promoções com sucesso em 29/11 e 5 em 02/12 | As de 29/11 são provas. As de 02/12 são os 4 serviços, e o Core conta duas vezes, porque a primeira promoção foi desfeita pelo rollback manual de prova. A consulta não conta o `rollback_manual` |
| Taxa de falha das alterações | A consulta dá 2 trocas sem sucesso em 9. Falhas reais: 0 em 7 | Os 2 `rollback` (29/11 e 02/12) foram provocados com `simular_falha` e não contam como falhas de uma alteração |
| Tempo de recuperação | 83 s com o rollback automático (do início da promoção ao fim do rollback, com os 30 s de observação); 42 s com o rollback manual | Medido nas provas: é o tempo do mecanismo, não de uma recuperação real. Em 29/11, sem blue-green, o rollback automático levou 77 s |
| Lead time | Do commit do `d477bf2` (2026-12-02T14:12:54Z, `git show -s --format=%cI d477bf2`) ao início da promoção: web 8 h 30 min 55 s, notificações 8 h 32 min 22 s, bilhetes 8 h 33 min 57 s, core 8 h 38 min 25 s (a promoção final às 22:54:21, 8 h 41 min 27 s) | Quase todo este tempo é espera pela ativação. O `d477bf2` é o último run verde das quatro pipelines na `main` (`gh run list --workflow ci-cd-<serviço>.yml --branch main`). Esperou pelo merge da ativação (PR #84, 19:39 UTC) e pelo arranque de ativação (22:38 UTC). As promoções vieram logo a seguir. Não é um lead time típico |

### Primeiro deploy completo da versão final

A ativação (run 46987008457, "Arranque da produção", 02/12, 22:38 UTC; 7.2 e 7.4) e as promoções para `d477bf2` (22:43 a 22:55 UTC) deixaram os 4 serviços em `d477bf2`, todos green, verificado na metro-prod. A 02/12 o login ainda estava indisponível, por falta de contexto seguro; desde 05/12 há HTTPS (7.6.1), e o Core e a Web App foram promovidos nesse dia para `47237e2`.

## 6.5 Builds e deploys falhados: bloqueio e rollback

| Falha | O que acontece | Prova |
| --- | --- | --- |
| Lint ou testes falhados, ou cobertura abaixo de 70% | O job `testes` falha; não há imagem, deploy nem testes de sistema | Run 42059327731 (05/11, "Parte um teste de propósito para demonstrar o bloqueio do deploy"): `Lint e testes` falhou, imagem e deploy `skipped`. Run 46167096924 (28/11, branch `teste/34-cobertura-abaixo`, sem o teste do `main.jsx`): igual, na Web App |
| Migração falhada em dev | O deploy para antes de recriar o serviço; a versão anterior continua a correr | Casos 7 e 8 dos testes das migrações (PR #80). Nenhum run real falhou aqui |
| Smoke test falhado em dev | Rollback para a imagem anterior e job falhado (`exit 1`), com `::error::` e `::warning::Rollback concluído` | Run 42060285063 (05/11, workflow da M2) e run 46003334169 (27/11, Core), ambos com `--simular-falha`: o log mostra "O smoke test falhou…" e "Rollback concluído" |
| Testes de sistema falhados | O run do serviço fica vermelho. A versão nova já está em dev (não há rollback neste job) | `servico.yml` l.288–290; `tests-sistema/README.md`. Nenhum run real falhou aqui |
| SHA sem run com sucesso na `main` | O job `verificar` falha em `ubuntu-latest`; a produção não é tocada e não há linha no histórico | Run 46257505243 (29/11): `##[error]O SHA … não tem nenhum run com sucesso de ci-cd-core.yml na main.`; job `promover` `skipped` |
| Versão nova falhada na verificação interna (produção) | A cor nova é parada, a linha do `.env` é reposta e o nginx não muda: o tráfego nunca lá chegou. Histórico `falhou_antes_da_troca` | `deploy/prod/BLUEGREEN.md`, "Troca de versão", passo 5; caso b1 da prova fora de produção (7.2). Nenhum run real falhou aqui |
| Verificação falhada depois da troca (produção) | Rollback automático para a cor anterior, que ainda está a correr. O workflow falha sempre, e o histórico regista `rollback` (a versão anterior voltou a servir) ou `rollback_falhou` | Run 46988695833 (02/12, `simular_falha=true`): linha `rollback` de 83 s, green → blue. Antes da ativação, com o `promover.sh`: run 46257175517 (29/11), "Rollback concluído: core de novo na versão 213bc02…", 77 s |
| Versão em produção com um problema que as verificações não apanham | Rollback manual pelo `rollback-prod.yml`, para a outra cor | Run 46989290501 (02/12): linha `rollback_manual` de 42 s, green → blue |
| Promoção interrompida a meio | O histórico regista `erro`; confirma-se à mão o `nginx/cores/ativas.conf`, as linhas `<SERVIÇO>_*_IMAGE` e os contentores das duas cores. Um `SIGKILL` não deixa linha | `deploy/prod/README.md`, "Histórico das promoções"; verificação local do PR #41 (SIGTERM a meio, com o `promover.sh`) |

Diferenças entre os dois rollbacks: o de dev recria o contentor com a imagem anterior, sem repetir o smoke test, e deixa o serviço uns segundos em baixo; o de produção volta para a cor anterior, que ainda corre, e verifica-a pelo nginx. Nenhum desfaz migrações, por isso cada script novo tem de funcionar com a versão anterior (7.4).

## 6.6 Números das execuções

Recolha a 02/12 com `gh run list`, anterior à ativação do blue-green: 203 execuções desde 04/11. Os 8 runs de produção dessa noite (1 arranque, 6 promoções, 1 das quais falha provocada, e 1 rollback manual) estão na 6.4 e não entram. Os números de 05/12, com mais 5 falhas reais, estão na 8.3.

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

- **Nenhuma execução cancelada**, embora a concurrency por serviço (#75) possa cancelar o run do meio com pushes seguidos.
- **As 6 falhas foram todas provocadas** (6.5): 2 bloqueios por testes (05/11 e 28/11), 3 smoke tests simulados com rollback (05/11 e 27/11 em dev, 29/11 em produção) e 1 promoção recusada por SHA sem run (29/11).

Análise na parte 8.
