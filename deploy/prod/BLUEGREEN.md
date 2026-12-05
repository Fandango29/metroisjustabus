# Blue-green e rollback (RNF-16, issues #77 e #76)

RNF-16: "Um deploy falhado em produção é revertido automaticamente. Deploy com health check falhado volta à versão anterior sem intervenção manual."

**Estado: ativo** a partir da ativação, que é o primeiro "Arranque da produção" (`arranque-prod.yml`) depois do merge da ativação. A partir daí:

- a promoção é feita pelo `promover-prod.yml`, com o `bluegreen.sh`;
- o rollback manual é feito pelo `rollback-prod.yml`;
- o esquema do Core e do Bilhetes é aplicado pelo `deploy/dev/migrar.sh`, no arranque e em cada promoção.

O `promover.sh` foi removido. Só existe na etiqueta `prod-antes-ativacao`, que serve para [reverter a ativação](#reverter-a-ativação).

## Ficheiros

| Ficheiro | O que é |
| --- | --- |
| `docker-compose.cores.yml` | Sobreposição do `docker-compose.yml` com duas cores por serviço (`core-blue`/`core-green`, `bilhetes-*`, `notificacoes-*`, `web-*`). Cada cor faz `extends` do serviço base e só muda a imagem, que vem da linha `<SERVIÇO>_<COR>_IMAGE` do `.env`. Os serviços base (`core`, …) ficam como modelo e não se arrancam. |
| `nginx/destinos-bluegreen.conf` | O `destinos.conf` sem os quatro upstreams dos serviços, que vêm de `cores/ativas.conf`. Na ativação, o arranque põe-no no lugar do `destinos.conf` da pasta fixa. O `destinos.conf` de antes do blue-green já não está no repositório (só na etiqueta `prod-antes-ativacao` e nas cópias da ativação). |
| `nginx/cores/ativas.conf` | **Gerado** pelo `bluegreen.sh`, nunca editado à mão. Tem os quatro upstreams (`server core-green:8000 resolve;`, …) e é a fonte da cor ativa de cada serviço. O script recusa um ficheiro que não seja exatamente o que ele geraria. |
| `bluegreen.sh` | Troca, rollback automático, rollback manual e `--gerar-inicial`. |
| `arrancar.sh` | Arranque: cópias de segurança (só na ativação), migrações, cores ativas e `destinos.conf` do blue-green. Ver [Arranque e ativação](#arranque-e-ativação). |
| `preparar-migracoes.sh` | Extrai o `migrar.sh` e os scripts do esquema de um SHA (`git archive`) para a promoção. Recusa um SHA anterior à #76. |
| `../../.github/workflows/promover-prod.yml` | Troca de versão de um serviço: `preparar-migracoes.sh` e `bluegreen.sh`. |
| `../../.github/workflows/rollback-prod.yml` | Rollback manual de um serviço: `bluegreen.sh --rollback`. |
| `testes-bluegreen/` | As provas fora de produção: `testar.sh` (troca e rollback, com o Core) e `testar-ativacao.sh` (a ativação), com as sobreposições `teste.yml`, `teste-ativacao.yml` e `teste-ativacao-cores.yml`. |

## Comandos na VM

Depois da ativação, o compose da pasta fixa usa sempre os dois ficheiros. Para não os repetir em cada comando, numa shell da VM:

```bash
cd ~/metroisjustabus-prod
export COMPOSE_FILE=docker-compose.yml:docker-compose.cores.yml
docker compose ps --format "{{.Service}} {{.Image}} {{.State}}"   # o que está a correr (e os SHAs)
cat nginx/cores/ativas.conf                                       # a cor ativa de cada serviço
docker compose logs --tail 100 core-blue                          # os logs de uma cor
```

## Troca de versão

Pelo workflow "Promover para produção" (inputs `servico`, `sha` e `simular_falha`):

```bash
gh workflow run promover-prod.yml -f servico=core -f sha=<sha>
gh run watch
```

1. **Quem lançou** (`autorizar-prod.yml`) e **o SHA tem um run com sucesso de `ci-cd-<serviço>.yml` na `main`** (job fora da VM). Se algum falhar, a produção não é tocada.
2. **Só no Core e no Bilhetes:** o `preparar-migracoes.sh <sha> <destino>` obtém o commit (`git fetch --depth=1 origin <sha>`, se ainda não estiver no checkout) e confirma que ele tem o `deploy/dev/migrar.sh`, o `deploy/dev/init-db` e o `deploy/dev/init-db-bilhetes` (`git cat-file -e`). Um SHA anterior à #76 não os tem e é recusado com uma mensagem clara, antes de qualquer `docker`. Depois extrai-os com `git archive` para uma pasta temporária em `$RUNNER_TEMP`, apagada no fim do passo. A promoção usa assim o esquema e o migrador **do SHA promovido**, e não os do checkout do workflow.
3. `bluegreen.sh --servico <s> --sha <sha> --quem <conta>` (no Core e no Bilhetes, com `--migracoes <destino>/deploy/dev/init-db[-bilhetes]` e `--migrar <destino>/deploy/dev/migrar.sh`; com `--simular-falha`, se o input estiver marcado). O script:
   1. valida os argumentos, ganha o [trinco](#trinco) e lê a cor ativa do `ativas.conf`;
   2. confirma a imagem no GHCR (`docker manifest inspect` e `docker pull`; nunca é construída na VM);
   3. **migrações** (só no Core e no Bilhetes): `migrar.sh --servico <s> --pasta <--migracoes>`, com os argumentos do compose da pasta fixa. Se falharem, nada muda;
   4. escreve a linha `<SERVIÇO>_<COR NOVA>_IMAGE` do `.env` e sobe a cor inativa com `up -d --no-deps --wait`. A linha é escrita numa cópia ao lado (`umask 077` e `chmod 600`), trocada com `mv`, e nunca é mostrada;
   5. **verificação pela rede interna, antes de receber tráfego:** a partir do contentor do nginx, `wget` a `http://<serviço>-<cor>:<porta>/health` e `/version`, que tem de ter o SHA pedido. Se falhar, a cor nova pára, a linha do `.env` é reposta e o nginx não muda: o tráfego nunca lá chegou (`falhou_antes_da_troca`);
   6. **troca:** gera o `ativas.conf` novo (escrito como `.novo` e trocado com `mv`, com uma cópia do anterior), corre `nginx -t` e `nginx -s reload`. Se o `nginx -t` falhar, repõe o ficheiro anterior e não há reload;
   7. **verificação pelo nginx da frente** (`http://localhost`): `/version` com o SHA novo e o health. Depois, uma **janela de observação** de 30 s, com os dois pedidos de 2 em 2 s. Qualquer falha dá **rollback automático**. O `--simular-falha` força a falha desta verificação (pede um caminho de health que não existe);
   8. se tudo correu bem, pára a cor anterior (`docker compose stop`). O contentor fica, para o rollback manual.

O reload do nginx é gradual: os pedidos em curso terminam nos workers antigos e os novos vão para a cor nova. Os upstreams usam o `resolve` (RNF-01). Promover o SHA que já está ativo não muda nada: só repete a verificação pelo nginx.

## Rollback

**Automático:** quando o passo 7 da troca falha. **Manual:** pelo workflow "Rollback da produção" (só o input `servico`; o histórico fica com `acao: rollback_manual`):

```bash
gh workflow run rollback-prod.yml -f servico=core
gh run watch
```

O workflow corre `bluegreen.sh --servico <s> --rollback --quem <conta>` na metro-prod, sem segredos nem SHA. O script:

1. sobe a outra cor, se estiver parada, com a imagem da sua linha do `.env` (sem migrações);
2. verifica-a pela rede interna, com o SHA da sua linha `_IMAGE`;
3. gera o `ativas.conf`, corre `nginx -t` e faz o reload;
4. verifica pelo nginx da frente que a cor ficou ativa (o SHA);
5. só então pára a cor de onde saiu.

Se o passo 4 falhar, o resultado é `rollback_falhou` e o script mostra o estado dos contentores das duas cores.

O rollback é um workflow próprio, e não um input do `promover-prod.yml`, por três razões:

- não tem SHA, e o `workflow_dispatch` não deixa um input ser obrigatório só numa das ações;
- o job que confirma o run da pipeline e o `simular_falha` não se aplicam;
- assim não há combinações de inputs inválidas a recusar, e o rollback fica com um nome à vista no separador Actions.

Os três workflows de produção (`arranque-prod.yml`, `promover-prod.yml` e `rollback-prod.yml`) usam o mesmo grupo de concurrency, `producao`, sem cancelar o que está a correr.

## Histórico

Cada troca e cada rollback acrescentam uma linha a `historico-promocoes.jsonl`. A linha tem as chaves das promoções de antes do blue-green, por isso as consultas das métricas DORA do `README.md` continuam a servir, e mais três:

- `acao`: `troca` ou `rollback_manual`;
- `cor_anterior`;
- `cor_nova`.

Resultados possíveis: `sucesso`, `rollback`, `falhou_antes_da_troca`, `rollback_falhou` e `erro` (o script parou a meio depois de alterar algo). A mesma linha vai para o resumo do job.

## Migrações com duas cores

As duas cores partilham a base. A migração aplica-se antes de a cor nova subir, por isso, durante a troca e depois de um rollback, **a versão anterior corre sobre o esquema novo**:

- cada migração tem de servir também a versão anterior do serviço (expand/contract): acrescentar colunas e tabelas, sim; remover ou renomear uma coluna, só numa versão posterior à que deixou de a usar;
- o rollback **não desfaz** migrações;
- as regras de `deploy/dev/README.md`, "Migrações do esquema", continuam a valer: nunca editar um script aplicado, sem `BEGIN`/`COMMIT` de topo e sem `CREATE INDEX CONCURRENTLY`.

## Relay do outbox com duas cores

Durante a troca, as duas cores do Core (ou do Bilhetes) correm o relay ao mesmo tempo. Não é preciso mudar o código (`app/relay.py`):

- cada lote é reservado com `FOR UPDATE SKIP LOCKED` numa transação: as duas cores nunca reservam a mesma linha;
- o publish só volta depois do ack do broker (publisher confirms), e só as linhas confirmadas são marcadas, na mesma transação;
- uma cor parada a meio de um lote desfaz a transação, as linhas voltam e a outra cor publica-as. Pode haver um duplicado: é a entrega "pelo menos uma vez", e os consumidores são idempotentes pelo `id_evento`;
- a ordem entre lotes de cores diferentes não é garantida; os consumidores usam o `ocorrido_em` (`docs/convencao-eventos.md`).

A prova do `testar.sh` (caso a) insere linhas no outbox durante a troca. Confirma que todas ficam publicadas e chegam à fila, e mostra quantos duplicados houve.

## Arranque e ativação

O workflow "Arranque da produção" corre o `arrancar.sh`. O mesmo script serve para a ativação e para os arranques seguintes. **Ativação** quer dizer que o `nginx/destinos.conf` da pasta fixa ainda não inclui o `cores/ativas.conf`. Por esta ordem:

1. Valida os argumentos e os segredos e confirma as quatro imagens no GHCR. Ganha o [trinco](#trinco).
2. **Só na ativação, antes de mudar qualquer coisa:** faz as [cópias de segurança](#cópias-de-segurança). Se uma falhar, o script para e nada mudou.
3. Copia a configuração para a pasta fixa, como antes, e também o `docker-compose.cores.yml`. O `destinos-bluegreen.conf` é copiado com o seu nome, e o `destinos.conf` da pasta não é tocado neste passo. As pastas `init-db*` continuam a ser copiadas, porque o `migrar.sh` as usa.
4. `bluegreen.sh --gerar-inicial`: tudo a blue. Se o `ativas.conf` já existir, fica como está.
5. Escreve o `.env` (`600`) e acrescenta as 8 linhas `<SERVIÇO>_BLUE_IMAGE` e `<SERVIÇO>_GREEN_IMAGE`:
   - a cor ativa de cada serviço fica com o SHA dado;
   - a cor inativa mantém a imagem que tinha no `.env` anterior (a versão para o rollback manual); sem uma imagem válida (na ativação), recebe a mesma da ativa;
   - as linhas `<SERVIÇO>_IMAGE` também ficam com o SHA dado, porque o compose base precisa delas.
6. `pull` e `up -d --wait` só da infraestrutura: as 4 bases, o RabbitMQ, o Keycloak e o nginx. **Na ativação, o `core-db` e o `bilhetes-db` são recriados uma vez**, porque perdem a montagem do `initdb.d`. O volume fica. Enquanto as bases arrancam, as rotas do Core e do Bilhetes dão erro (a [prova](#prova-fora-de-produção) mede essa janela). **Na primeira ativação com o HTTPS (#106), o nginx também é recriado uma vez**, porque o compose mudou as portas, o `user` e o volume dos certificados: durante alguns segundos (2 a 4 s na prova) nenhuma rota responde. As trocas seguintes (`bluegreen.sh`) não o recriam: só mudam o `cores/ativas.conf` e fazem `nginx -s reload`; os arranques seguintes com a mesma configuração também não (caso c da prova).
7. **Migrações:** `migrar.sh --servico core --pasta <pasta fixa>/init-db` e o mesmo para o Bilhetes, com `init-db-bilhetes`, com os argumentos do compose da pasta fixa. Na ativação, a linha de base regista o que o `initdb.d` aplicou sem o correr, e aplica o resto, cada script na sua transação. Se uma falhar, o script para e os serviços que estavam a correr continuam a servir com o `destinos.conf` anterior.
8. `up -d --no-deps --wait` só das cores ativas (`core-blue`, …). Se falhar, o script para e os serviços que estavam a correr continuam.
9. Se o `destinos.conf` for diferente do `destinos-bluegreen.conf`, guarda o atual em `destinos.conf.anterior` e troca-o com `mv`. Corre `nginx -t` (se falhar, repõe o anterior) e faz o reload, como em todos os arranques.
10. Verifica tudo pelo nginx, como antes: os SHAs, o Keycloak e o `X-Correlation-ID`. **Na ativação, se a verificação falhar:** repõe o `destinos.conf.anterior` e faz o reload. O tráfego volta aos contentores sem cor, que ainda estão a correr, e o script termina com erro.
11. Só depois disso remove os contentores antigos sem cor (`compose rm -sf core bilhetes notificacoes web`). Nos arranques seguintes, este passo não faz nada.

No fim, o resumo do job mostra a cor ativa e o SHA de cada serviço, as cópias (na ativação) e a `esquema_migracoes` do Core e do Bilhetes.

**Arranques seguintes**, com os SHAs que estão em produção (cor ativa e SHA de cada serviço, ver [Comandos na VM](#comandos-na-vm)): nada é recriado e não há cópias novas (caso c da prova). Se um SHA for diferente do da cor ativa, essa cor é recriada no lugar, com uma paragem curta, como antes do blue-green. Para mudar de versão usa-se a promoção.

## Cópias de segurança

Na ativação, antes de mudar qualquer coisa, o arranque guarda em `~/metroisjustabus-prod/copias/antes-ativacao-<UTC>/` (pasta `700`, ficheiros `600`):

- o `.env`, o `docker-compose.yml` e o `nginx/destinos.conf` de antes da ativação;
- `core.dump`, `bilhetes.dump`, `notificacoes.dump` e `keycloak.dump`: o `pg_dump -Fc` de cada base, feito com `docker compose exec -T <base>` (psql do contentor, pelo socket local, sem password nos argumentos).

**Onde fica a `copias/`:** fora de todas as montagens. As montagens com ficheiros da pasta fixa são `./nginx` e `./nginx/conf.d` (nginx), `./keycloak` (keycloak) e `./init-db-notificacoes` (notificacoes-db). As do `./init-db` e do `./init-db-bilhetes` saíram com a ativação. A raiz da pasta fixa não está montada em nenhum contentor, e a `copias/` fica na raiz.

O arranque confirma-o antes de copiar: lê as montagens do compose antigo e do novo (`docker compose config`) e recusa se a pasta das cópias ficar dentro de alguma. A prova confirma também, pelo `docker inspect` (Mounts) de todos os contentores, que nenhum vê a `copias/`.

As cópias contêm passwords (o `.env`) e os dados das contas: nunca saem da VM e não se apagam enquanto a ativação puder ser revertida.

## Reverter a ativação

Pré-condições:

- as cópias em `~/metroisjustabus-prod/copias/antes-ativacao-<UTC>/`, feitas pelo próprio arranque;
- a etiqueta `prod-antes-ativacao` no commit da `main` de antes do merge da ativação.

Passos:

1. Ver os SHAs em produção, nas cores ativas: `docker compose -f docker-compose.yml -f docker-compose.cores.yml ps` e `cat nginx/cores/ativas.conf`.
2. Correr o **Arranque da produção** com "Use workflow from" = etiqueta `prod-antes-ativacao` e com esses SHAs. O `arrancar.sh` dessa etiqueta:
   - repõe o compose sem cores, com o `initdb.d` (é ignorado, porque o volume não está vazio), e o `destinos.conf` sem cores;
   - sobe os serviços sem cor e remove as cores como órfãs (`--remove-orphans`).

   **Há uma paragem curta**, entre o `up` e o reload do nginx. A prova não a mede, porque o script antigo só funciona com o GHCR.
3. As promoções seguintes também são feitas a partir da etiqueta: o **Promover** com "Use workflow from" = `prod-antes-ativacao` (o `promover.sh` antigo).
4. O esquema fica como está. As migrações são só expand: o Bilhetes antigo funciona com o 02 a 04. A tabela `esquema_migracoes` fica na base, sem efeito.
5. **Só se os dados ficarem estragados** (não é de esperar, porque cada script corre na sua transação): repor o dump dessa base. A base é apagada e criada de novo, vazia, e o dump é reposto nela. Não se usa o `pg_restore --clean`, porque deixaria o que foi criado depois da cópia (a `esquema_migracoes`, a `outbox` do Bilhetes) ao lado do esquema antigo. Com o serviço dessa base parado, na VM (o `POSTGRES_USER` do contentor é o dono da base e superutilizador):

   ```bash
   cd ~/metroisjustabus-prod
   C=copias/antes-ativacao-<UTC>
   repor() {   # repor <base> <ficheiro .dump>
     docker compose exec -T "$1" sh -c 'dropdb -U "$POSTGRES_USER" --maintenance-db=postgres "$POSTGRES_DB" &&
       createdb -U "$POSTGRES_USER" --maintenance-db=postgres -O "$POSTGRES_USER" "$POSTGRES_DB"' &&
     docker compose exec -T "$1" sh -c 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <"$2"
   }
   docker compose stop core         && repor core-db         "$C/core.dump"         && docker compose start core
   docker compose stop bilhetes     && repor bilhetes-db     "$C/bilhetes.dump"     && docker compose start bilhetes
   docker compose stop notificacoes && repor notificacoes-db "$C/notificacoes.dump" && docker compose start notificacoes
   docker compose stop keycloak     && repor keycloak-db     "$C/keycloak.dump"     && docker compose start keycloak
   ```

   Só se repõe a base que estiver estragada. Os nomes dos serviços são os de depois do passo 2, sem cor. Uma base reposta volta ao estado do momento da cópia: o que foi escrito depois perde-se.
6. Para ativar de novo mais tarde, corre-se o arranque da `main`, que volta a fazer as cópias. Reaproveita o `ativas.conf` que ficou na pasta e as cores dele. Uma base reposta no passo 5 volta sem a `esquema_migracoes` (a cópia é de antes dela), por isso a linha de base deteta o esquema outra vez.

A reposição do passo 5 foi experimentada num PostgreSQL 16.16 descartável: um dump, os dados estragados e uma coluna e uma tabela criadas depois. Depois do `repor`, ficaram só a tabela e os dados do dump.

## Trinco

Só uma operação de cada vez por pasta, no `bluegreen.sh` e no `arrancar.sh`. O script cria a pasta `~/metroisjustabus-prod/.bluegreen.trinco` (o `mkdir` é atómico; o Git Bash não tem `flock`) e apaga-a ao sair, também com erro, `SIGTERM` ou `Ctrl+C`. O `--gerar-inicial`, chamado pelo arranque, não usa o trinco. Os workflows usam ainda o grupo de concurrency `producao`.

Se o script for morto à força (`kill -9`, VM desligada), o trinco fica, e a operação seguinte recusa com "Outra operação blue-green está a correr". Para o tirar:

1. confirmar que nenhum `bluegreen.sh` ou `arrancar.sh` está a correr (`pgrep -af 'bluegreen.sh|arrancar.sh'`) e que nenhum job de produção está em curso;
2. ver o estado deixado: `tail -n 1 historico-promocoes.jsonl`, `cat nginx/cores/ativas.conf` e `docker compose -f docker-compose.yml -f docker-compose.cores.yml ps -a`;
3. `rmdir ~/metroisjustabus-prod/.bluegreen.trinco`.

## Prova fora de produção

Duas provas, ambas com `docker`, `jq`, `curl` e `openssl` (no Windows, `winget install jqlang.jq`). Nenhuma usa o projeto de dev nem a produção, e nenhuma lê um `.env` real.

- Cada uma copia os ficheiros para uma pasta temporária, que faz de pasta fixa, com um `.env` falso e passwords geradas no momento.
- Cada uma corre num projeto próprio (`-p metro-testes-…-<pid>`), com uma label `metro.testes=…` em tudo, e o nginx só em `127.0.0.1`.
- No fim, também quando falham, fazem `down -v` dos projetos e apagam as imagens e a pasta temporária. No início, apagam os restos de execuções anteriores com a mesma label.
- Todos os casos correm com tráfego contínuo pelo nginx. Contam os pedidos e os erros (código HTTP fora de 2xx, ou falha de ligação) e exigem pelo menos 100 pedidos, para o "0 erros" ter significado.

### Troca e rollback (`testar.sh`)

```bash
bash deploy/prod/testes-bluegreen/testar.sh                                     # portátil (Git Bash)
BLUEGREEN_ETIQUETA=bluegreen-metrodev bash deploy/prod/testes-bluegreen/testar.sh  # metro-dev
```

Sobe só o nginx, o `core-db`, o `rabbitmq` e as duas cores do Core, com a label `metro.testes=<BLUEGREEN_ETIQUETA>` e as bases em tmpfs. Usa três imagens locais do Core:

- A e B são o mesmo código, com SHAs falsos diferentes;
- C arranca mas nunca responde, como uma versão que encrava no arranque. Nunca fica saudável, e a espera do `up --wait` esgota-se com tráfego a passar.

O tráfego vai para `/api/core/health` e `/api/core/linhas`.

| Caso | Operação | Esperado |
| --- | --- | --- |
| a | Troca A → B, com linhas novas no outbox durante a troca | 0 erros, green ativa com B, blue parada; todo o outbox publicado e na fila |
| b1 | Troca para C | `falhou_antes_da_troca`: o nginx não muda, B continua a servir, 0 erros |
| b2 | Troca com `--simular-falha` | A troca acontece, a verificação falha, rollback automático para B, 0 erros |
| c | `--rollback` manual | Volta à outra cor, confirmada pelo SHA na frente, 0 erros |

Em todos, uma linha nova e certa no histórico. Esta prova cobre só o Core; o mecanismo é o mesmo nos outros serviços (a mesma sobreposição e o mesmo script).

### Ativação (`testar-ativacao.sh`)

No portátil (Git Bash), a partir do repositório:

```bash
bash deploy/prod/testes-bluegreen/testar-ativacao.sh
```

Na metro-dev, num clone com o histórico (o estado de partida sai do commit `56eae29`, e o caso e usa o commit anterior ao `d477bf2`), com o ramo a provar em `HEAD`. A prova corre a partir de uma cópia (`git archive HEAD`) numa pasta temporária, em segundo plano:

```bash
cd <clone>                                    # git fetch origin && git checkout <ramo> && git pull
T=$(mktemp -d) && L=$(mktemp --suffix=.log)
git archive HEAD | tar -x -C "$T"
ATIVACAO_ETIQUETA=ativacao-metrodev ATIVACAO_REPO="$PWD" \
  nohup bash "$T/deploy/prod/testes-bluegreen/testar-ativacao.sh" >"$L" 2>&1 &
tail -f "$L"                                  # até "OK 5/5" (ou "FALHOU"); Ctrl+C sai do tail
rm -rf "$T"                                   # no fim; a prova já desceu o projeto e apagou as imagens
docker ps -a --filter label=metro.testes=ativacao-metrodev   # vazio
```

O estado de partida é a produção de antes da ativação:

- o `docker-compose.yml`, o nginx e o realm do commit `56eae29` (serviços sem cor, `initdb.d`);
- o `init-db` do Core (01 a 03) e só o 01 do Bilhetes, como o volume de produção;
- as sobreposições `teste-ativacao.yml` (nos dois composes) e `teste-ativacao-cores.yml` (nas cores);
- as bases com volumes com nome, como em produção, porque o `core-db` e o `bilhetes-db` são recriados e os dados têm de sobreviver. Os volumes têm a label e saem com o `down -v`;
- dados semeados por psql: uma linha e uma paragem no Core; no Bilhetes, um tipo com viagens, um passe e um bilhete de cada, com o `fim_validade` vazio (para o `UPDATE` do 03). Antes da ativação, é guardado um hash por tabela.

As imagens são locais: core A e C (C nunca fica saudável), bilhetes A e B (o mesmo código), notificações A e web A. O tráfego vai para `/api/core/linhas`, `/api/bilhetes/tipos-bilhete`, `/api/notificacoes/health` e `/`. Por rota, contam-se os pedidos e os erros, mede-se a maior janela de erros em segundos e mostram-se os códigos dos erros (`ligacao_7`: nada a escutar na porta, o nginx a ser recriado; `502`: o serviço atrás do nginx).

Nos casos a e d, durante o arranque, a janela de erros é medida e mostrada em todas as rotas, em vez de se exigir 0: nas rotas com base, a recriação das bases (sem máximo); nas rotas sem base (`/api/notificacoes/health` e `/`), a recriação do nginx da ativação do HTTPS, no máximo 10 s (`JANELA_MAXIMA_NGINX`). Nos casos b, c e e, e no caso d depois da falha, exigem-se 0 erros em todas as rotas.

| Caso | Operação | Confirma |
| --- | --- | --- |
| a | Ativação (`arrancar.sh`) | `esquema_migracoes`: core 01 a 03 `linha de base`; bilhetes 01 `linha de base` e 02 a 04 `aplicada`. `ativas.conf` tudo a blue, 4 `*-blue` saudáveis, 0 contentores sem cor, sem a montagem do `initdb.d` (`docker inspect`). SHAs pela frente. Dados: hashes iguais, exceto o `inicio_validade` e o `fim_validade` do bilhete com viagens, que são verificados contra a fórmula do 03 (o do passe fica vazio). Cópias: `pg_restore --list` dos 4 dumps (com dados de tabelas no core, no bilhetes e no keycloak; a base das Notificações ainda não tem tabelas), `.env` `600`, pasta `700` (só em Linux: no Git Bash o `chmod` não muda as permissões do NTFS) e a `copias/` fora das montagens de todos os contentores. Erros: a janela é medida e mostrada em todas as rotas (recriação das bases e do nginx); nas rotas sem base, no máximo 10 s |
| b | Troca do bilhetes A → B, como o workflow (`preparar-migracoes.sh` com o `HEAD`, e depois o `bluegreen.sh` com `--migracoes` e `--migrar`) | 0 erros, bilhetes-green ativo, o `migrar.sh` sem nada novo |
| c | Arranque outra vez com os SHAs em produção (core A, bilhetes B) | O bilhetes continua green, nenhum contentor recriado (IDs iguais), 0 erros, cópias não repetidas |
| d | Falha na ativação: num estado de partida novo, `--core` com a imagem C | O script para no passo 8 (cores), o `destinos.conf` não muda e os serviços sem cor continuam a servir: durante o arranque, a janela da recriação do nginx (e das bases) é medida, no máximo 10 s nas rotas sem base; depois da falha, 0 erros em todas as rotas |
| e | `preparar-migracoes.sh` com um SHA anterior à #76 (`d477bf2^`) | Recusa com a mensagem certa e código ≠ 0, o destino fica vazio e nenhum contentor do projeto muda (IDs e estado iguais) |

Saída: uma linha por caso com os totais, e "OK 5/5".
