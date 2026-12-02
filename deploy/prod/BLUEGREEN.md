# Blue-green e rollback (RNF-16, issue #77)

RNF-16: "Um deploy falhado em produção é revertido automaticamente. Deploy com health check falhado volta à versão anterior sem intervenção manual."

**Estado: preparado e provado fora de produção, ainda não ativo.** A produção continua a promover com o `promover.sh` (ver `README.md`, "Promover um serviço"). Os passos para ativar estão em [Ativação em produção](#ativação-em-produção).

## Ficheiros

| Ficheiro | O que é |
| --- | --- |
| `docker-compose.cores.yml` | Sobreposição do `docker-compose.yml` com duas cores por serviço (`core-blue`/`core-green`, `bilhetes-*`, `notificacoes-*`, `web-*`). Cada cor faz `extends` do serviço base; só muda a imagem, que vem da linha `<SERVIÇO>_<COR>_IMAGE` do `.env`. |
| `nginx/destinos-bluegreen.conf` | O `destinos.conf` sem os quatro upstreams dos serviços, que vêm de `cores/ativas.conf`. Na ativação passa a ser o `destinos.conf`. |
| `nginx/cores/ativas.conf` | **Gerado** pelo `bluegreen.sh`, nunca editado à mão. Tem os quatro upstreams (`server core-green:8000 resolve;`, …) e é a fonte da cor ativa de cada serviço. O script recusa um ficheiro que não seja exatamente o que ele geraria. |
| `bluegreen.sh` | Troca, rollback automático, rollback manual e `--gerar-inicial`. |
| `testes-bluegreen/` | A prova fora de produção (`testar.sh` e a sobreposição `teste.yml`). |

## Troca de versão

```bash
cd ~/metroisjustabus-prod
./bluegreen.sh --servico core --sha <sha> --quem <conta> --migracoes <pasta dos scripts do esquema desse SHA>
```

1. Valida os argumentos, ganha o [trinco](#trinco) e lê a cor ativa do `ativas.conf`.
2. Confirma a imagem no GHCR (`docker manifest inspect` e `docker pull`; nunca é construída na VM).
3. **Migrações** (só no Core e no Bilhetes): `migrar.sh --servico <s> --pasta <--migracoes>`, com os argumentos do compose da pasta fixa. Se falharem, nada muda.
4. Escreve a linha `<SERVIÇO>_<COR NOVA>_IMAGE` do `.env` (cópia ao lado com `umask 077` e `chmod 600`, trocada com `mv`; a linha nunca é mostrada) e sobe a cor inativa com `up -d --no-deps --wait`.
5. **Verificação pela rede interna, antes de receber tráfego:** a partir do contentor do nginx (`wget` a `http://<serviço>-<cor>:<porta>/health` e `/version`, que tem de ter o SHA pedido). Se falhar, a cor nova pára, a linha do `.env` é reposta e o nginx não muda: o tráfego nunca lá chegou (`falhou_antes_da_troca`).
6. **Troca:** gera o `ativas.conf` novo (escrito como `.novo` e trocado com `mv`, com uma cópia do anterior), corre `nginx -t` e `nginx -s reload`. Se o `nginx -t` falhar, repõe o ficheiro anterior e não há reload.
7. **Verificação pelo nginx da frente** (`--url-local`, por omissão `http://localhost`): `/version` com o SHA novo e o health. Depois, uma **janela de observação** (`--observar`, 30 s por omissão) com os dois pedidos de 2 em 2 s. Qualquer falha dá **rollback automático**. `--simular-falha` força a falha da verificação, como no `promover.sh`.
8. Se tudo correu bem, pára a cor anterior (`docker compose stop`). O contentor fica, para o rollback manual.

O reload do nginx é gradual: os pedidos em curso terminam nos workers antigos e os novos vão para a cor nova. Os upstreams usam o `resolve` (RNF-01); a prova mede se há erros logo a seguir ao reload, enquanto o nome novo é resolvido.

## Rollback

**Automático** (passo 7 falhou), ou **manual**:

```bash
./bluegreen.sh --servico core --rollback --quem <conta>
```

1. Sobe a outra cor, se estiver parada (com a imagem da sua linha do `.env`; não há migrações).
2. Verifica-a pela rede interna, com o SHA da sua linha `_IMAGE`.
3. Gera o `ativas.conf`, `nginx -t` e reload.
4. Verifica pelo nginx da frente que a cor ficou ativa (o SHA).
5. Só então pára a cor de onde saiu.

Se o passo 4 falhar, o resultado é `rollback_falhou` e o script mostra o estado dos contentores das duas cores.

## Histórico

Cada troca e rollback acrescenta uma linha a `historico-promocoes.jsonl`, com as chaves do `promover.sh` (as consultas das métricas DORA do `README.md` continuam a servir) e mais três: `acao` (`troca` ou `rollback_manual`), `cor_anterior` e `cor_nova`. Resultados: `sucesso`, `rollback`, `falhou_antes_da_troca`, `rollback_falhou` e `erro` (o script parou a meio depois de alterar algo). A mesma linha vai para o resumo do job.

## Migrações com duas cores

As duas cores partilham a base. A migração aplica-se antes de a cor nova subir, por isso, durante a troca e depois de um rollback, **a versão anterior corre sobre o esquema novo**:

- cada migração tem de servir também a versão anterior do serviço (expand/contract): acrescentar colunas e tabelas, sim; remover ou renomear uma coluna, só numa versão posterior à que deixou de a usar;
- o rollback **não desfaz** migrações;
- as regras de `deploy/dev/README.md`, "Migrações do esquema", continuam a valer (nunca editar um script aplicado, sem `BEGIN`/`COMMIT` de topo, sem `CREATE INDEX CONCURRENTLY`).

## Relay do outbox com duas cores

Durante a troca, as duas cores do Core (ou do Bilhetes) correm o relay ao mesmo tempo. Não é preciso mudar o código (`app/relay.py`):

- cada lote é reservado com `FOR UPDATE SKIP LOCKED` numa transação: as duas cores nunca reservam a mesma linha;
- o publish só volta depois do ack do broker (publisher confirms), e só as linhas confirmadas são marcadas, na mesma transação;
- uma cor parada a meio de um lote desfaz a transação, as linhas voltam e a outra cor publica-as. Pode haver um duplicado: é a entrega "pelo menos uma vez", e os consumidores são idempotentes pelo `id_evento`;
- a ordem entre lotes de cores diferentes não é garantida; os consumidores usam o `ocorrido_em` (`docs/convencao-eventos.md`).

A prova (caso a) insere linhas no outbox durante a troca e confirma que todas ficam publicadas e chegam à fila, e mostra quantos duplicados houve.

## Trinco

Só uma operação blue-green de cada vez por pasta: o script cria a pasta `~/metroisjustabus-prod/.bluegreen.trinco` (o `mkdir` é atómico; o Git Bash não tem `flock`) e apaga-a ao sair, também com erro, `SIGTERM` ou `Ctrl+C`. Os workflows usam ainda o grupo de concurrency `producao`.

Se o script for morto à força (`kill -9`, VM desligada), o trinco fica e a operação seguinte recusa com "Outra operação blue-green está a correr". Para o tirar:

1. confirmar que nenhum `bluegreen.sh` está a correr (`pgrep -af bluegreen.sh`) e que nenhum job de produção está em curso;
2. ver o estado deixado: `tail -n 1 historico-promocoes.jsonl`, `cat nginx/cores/ativas.conf` e `docker compose -f docker-compose.yml -f docker-compose.cores.yml ps -a`;
3. `rmdir ~/metroisjustabus-prod/.bluegreen.trinco`.

## Prova fora de produção

```bash
bash deploy/prod/testes-bluegreen/testar.sh                                     # portátil (Git Bash)
BLUEGREEN_ETIQUETA=bluegreen-metrodev bash deploy/prod/testes-bluegreen/testar.sh  # metro-dev
```

Precisa de `docker`, `jq`, `curl` e `openssl` (no Windows, `winget install jqlang.jq`). Copia `deploy/prod` para uma pasta temporária, que faz de pasta fixa (lá, o `destinos-bluegreen.conf` passa a `destinos.conf`), com um `.env` falso e passwords geradas no momento. Sobe só o nginx, o `core-db`, o `rabbitmq` e as duas cores do Core, num projeto próprio (`-p metro-testes-bluegreen-<pid>`) com a label `metro.testes=<BLUEGREEN_ETIQUETA>`, o nginx só em `127.0.0.1` e as bases em tmpfs. Nunca usa o projeto de dev nem a produção. No fim, também quando falha, faz `down -v` do projeto e apaga as imagens e a pasta temporária; no início, apaga os restos de execuções anteriores com a mesma label.

Imagens locais do Core: A e B são o mesmo código com SHAs falsos diferentes; C arranca mas nunca responde (como uma versão que encrava no arranque), por isso nunca fica saudável e a espera do `up --wait` esgota-se com tráfego a passar. Todos os casos correm com tráfego contínuo pelo nginx (`/api/core/health` e `/api/core/linhas`), contam os pedidos e os erros por tipo (código HTTP fora de 2xx, ou falha de ligação) e exigem pelo menos 100 pedidos durante a operação, para o "0 erros" ter significado:

| Caso | Operação | Esperado |
| --- | --- | --- |
| a | Troca A → B, com linhas novas no outbox durante a troca | 0 erros, green ativa com B, blue parada; todo o outbox publicado e na fila |
| b1 | Troca para C | `falhou_antes_da_troca`: o nginx não muda, B continua a servir, 0 erros |
| b2 | Troca com `--simular-falha` | A troca acontece, a verificação falha, rollback automático para B, 0 erros |
| c | `--rollback` manual | Volta à outra cor, confirmada pelo SHA na frente, 0 erros |

Em todos, uma linha nova e certa no histórico.

**Limitação:** a prova cobre só o Core. O mecanismo é o mesmo para o Bilhetes, as Notificações e a Web App (a mesma sobreposição, o mesmo script; só mudam a porta da web, 8080, e a verificação da web pela página `/`).

## Ativação em produção

Fora da #77. Passos, por esta ordem, numa janela combinada:

1. **Arranque** (`arrancar.sh`): copia o `docker-compose.cores.yml` e o `destinos-bluegreen.conf` (como `destinos.conf`), escreve as linhas `<SERVIÇO>_BLUE_IMAGE`/`_GREEN_IMAGE` (blue com o SHA em produção), corre `bluegreen.sh --gerar-inicial` (tudo a blue) e arranca as cores blue em vez dos serviços base, ou seja, `core` → `core-blue`, e o mesmo nos outros.
2. **Migrações:** saem as montagens `initdb.d` do Core e do Bilhetes do `docker-compose.yml` de produção, e o arranque passa a correr o `migrar.sh` (desenho em `README.md`, "Migrações automáticas").
3. **Promoção:** o `promover-prod.yml` passa a chamar o `bluegreen.sh` em vez do `promover.sh`, com `--migracoes` apontando para os scripts do SHA promovido (`git archive <sha> deploy/dev/init-db…` para uma pasta temporária). A autorização (`autorizar-prod.yml`), a confirmação do run da pipeline e o grupo `producao` ficam iguais.
4. **Documentação:** uma ligação a este ficheiro a partir do `README.md` ("Preparação do blue-green"), e o `CLAUDE.md` atualizado.
