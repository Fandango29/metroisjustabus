# Testes de falha (#109)

Prova que, ao parar o RabbitMQ ou matar um consumidor a meio, nenhum evento se perde nem conta duas vezes (outbox, entrega pelo menos uma vez e consumidores idempotentes). Fora de produção: projeto compose próprio (`metro-falha-<FALHA_ETIQUETA>`, label `metro.testes=<FALHA_ETIQUETA>`), `--env-file` falso, sem portas publicadas, bases em tmpfs; tudo é removido no fim, também quando falha.

## Casos

| Caso | O que faz | O que prova |
| --- | --- | --- |
| a | Para o RabbitMQ, escreve `FALHA_N` `BilheteValidado` e volta a arrancá-lo | Os eventos esperam no outbox e contam-se todos, uma vez |
| b | Com o Core parado, enche a fila `core.lotacao`; arranca-o e mata-o (SIGKILL) a meio | Nenhuma validação se perde nem conta duas vezes (`eventos_processados`) |
| c | `FALHA_S` subscrições, metade com `app` e `email`; mata as Notificações a meio da transação de uma perturbação | Exatamente `S + S/2` notificações, uma por (passageiro, canal) |
| d | Publica de novo o mesmo evento (`publicado_em = NULL`) | O efeito não muda: ocupação 1 e 5 notificações |

Os eventos são escritos diretamente no `outbox` do produtor, com o envelope de `app/envelope.py`. Pela API seria preciso o Keycloak, o cliente `validador` e passageiros com bilhetes; assim testa-se só o que importa aqui: relay → broker → consumidor.

## Como correr na metro-dev

Pré-requisito: `docker login ghcr.io` (já feito pelo runner).

No portátil:

```bash
git bundle create 109.bundle test/109-testes-falha
scp 109.bundle <utilizador>@<metro-dev>:
```

Na VM:

```bash
T=$(mktemp -d); git clone -q -b test/109-testes-falha 109.bundle "$T"
L=~/testes-falha-$(date -u +%Y%m%dT%H%M%SZ).log
nohup bash "$T/deploy/dev/testes-falha/testar.sh" >"$L" 2>&1 &
tail -f "$L"
rm -rf "$T"
docker ps -a --filter label=metro.testes=falha   # deve estar vazio
```

Esperado: as imagens usadas (etiqueta, digest e ID), uma linha por caso, `Resumo: …` e `OK 4/4`.

Variáveis opcionais: `FALHA_TAG` (omissão `dev-latest`, ou um SHA), `FALHA_REGISTO`, `FALHA_ETIQUETA` (omissão `falha`), `FALHA_N` (2000) e `FALHA_S` (3000). Se o caso b ou o c disser "não foi a meio", aumenta o `FALHA_N` ou o `FALHA_S`.
