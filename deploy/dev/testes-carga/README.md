# Prova de carga (#117)

Mede dois requisitos com o k6 (`grafana/k6`, versão fixa em `CARGA_IMAGEM_K6`):

| Requisito | Cenário | Limite |
| --- | --- | --- |
| RNF-07 | 50 VUs durante 60 s em `GET /linhas/{id}/horario?data=` (várias linhas, hoje e os 6 dias seguintes) | p95 < 500 ms, erros < 1% |
| RNF-08 | 20 `POST /validacoes`/s durante 60 s, depois dos horários, com o cliente `validador` (client credentials) | p95 < 300 ms, sem erros |

No fim: uma linha `Resumo:` (p95, p99, pedidos/s e erros de cada cenário) e `OK`/`FALHA` por requisito.

## O que a validação mede

Os códigos vêm de bilhetes reais que já existem em dev. Cada pedido tem uma chave nova, por isso há três resultados: **201** (aceite, com escritas: validação, bilhete e outbox), **200** (revalidação na mesma viagem ou recusa, só leitura) e erro. Um bilhete simples fica esgotado depois da primeira aceite, por isso, com poucos bilhetes, quase todos os pedidos acabam em 200. O `Resumo:` mostra as contagens de 201 e de 200: o p95 do RNF-08 só vale como prova do caminho de escrita na proporção de 201 que ali aparecer. As recusas de negócio (200) não contam como erro; 5xx, 401 e 4xx de formato contam.

## Como correr na metro-dev

Só com o ambiente de dev já a correr (Core 8000, Bilhetes 8001, Keycloak 8080) e pelo menos 20 bilhetes válidos (compra-os na Web App ou na API).

No portátil:

```bash
git bundle create 117.bundle test/117-carga
scp 117.bundle <utilizador>@<metro-dev>:
```

Na VM:

```bash
T=$(mktemp -d); git clone -q -b test/117-carga 117.bundle "$T"
read -rsp "Segredo do cliente validador: " VALIDADOR_CLIENT_SECRET; echo
export VALIDADOR_CLIENT_SECRET
L=~/testes-carga-$(date -u +%Y%m%dT%H%M%SZ).log
nohup bash "$T/deploy/dev/testes-carga/testar.sh" >"$L" 2>&1 &
unset VALIDADOR_CLIENT_SECRET
tail -f "$L"
rm -rf "$T"
docker ps -a --filter label=metro.testes=carga   # deve estar vazio
```

Os códigos dos bilhetes lêem-se da base do Bilhetes de dev (consulta só de leitura, `docker exec` ao contentor `bilhetes-db` do projeto `metroisjustabus-dev`), para um ficheiro 600 numa pasta temporária que se apaga no fim; nunca se imprimem nem vão para o repositório. Menos de 20 códigos: recusa. Em alternativa, `CARGA_CODIGOS=<ficheiro>` (um código por linha, como o do simulador).

**Semeadura opcional:** `CARGA_SEMEAR=<N>` (ex.: 1500) insere, antes da carga, N bilhetes simples válidos (60 min) na base do Bilhetes **de dev**, com `docker exec` + `psql` (credenciais do próprio contentor, nunca impressas), numa só transação, com as colunas e o formato do código da compra, passageiro `carga-teste`. Os códigos vão para o ficheiro 600 temporário; só se imprime a contagem. **Os bilhetes ficam em dev** depois da prova (e as validações aceites também). Cada pedido de validação usa um código diferente, por ordem, por isso, com N ≥ `CARGA_RITMO` × `CARGA_DURACAO` (20 × 60 = 1200), todas são primeiras validações aceites (201); com N menor, o script avisa. Sem `CARGA_SEMEAR`, menos de 20 códigos continua a recusar.

## O segredo do validador

É gerado pelo Keycloak (Admin Console → cliente `validador` → Credentials) e nunca vai para o repositório, para o ecrã nem para um ficheiro. Lê-se com `read -rs` (sem eco), como acima; vai para o contentor com `-e VALIDADOR_CLIENT_SECRET` (sem valor na linha de comandos). Se o token vier de um emissor diferente do esperado pelos serviços (`KEYCLOAK_ISSUER`, `http://localhost:8080/realms/metroisjustabus` em dev), as validações dão 401 e o `testar.sh` diz-o; usa então `CARGA_KEYCLOAK_URL` igual ao issuer.

## Opções

- `CARGA_CENARIOS=horarios|validacoes|todos` (omissão `todos`). Com `horarios` não é preciso o segredo do validador e não se semeiam nem leem códigos (`CARGA_SEMEAR` e `CARGA_CODIGOS` são recusados); o RNF-08 sai "não medido". Com `validacoes`, o RNF-07 sai "não medido".
- `CARGA_PAUSA=<segundos>` (omissão `0`, como até aqui): pausa de cada utilizador entre pedidos no cenário dos horários. A linha `Resumo:` mostra `pausa=Xs` nos horários. **Uma medição com pausa é um cenário à parte** (utilizadores com um ritmo mais realista) e **nunca substitui o pior caso** (50 utilizadores sem pausa), que é o que prova o RNF-07.

## Porque só em dev

- O script recusa qualquer URL cujo host não seja `localhost`, `127.0.0.1` ou um IP da própria VM.
- As validações aceites escrevem dados e eventos (lotação) reais; em produção seria sujar dados verdadeiros e arriscar a disponibilidade para os utilizadores.
- 50 utilizadores a pedir sem pausa é, para um serviço partilhado, indistinguível de um ataque de negação de serviço.
- O k6 corre na mesma VM que os serviços (partilham CPU): é uma medição conservadora e não de uma rede real.

## Variáveis

`CARGA_VUS` (50), `CARGA_DURACAO` (60), `CARGA_RITMO` (20), `CARGA_PAUSA` (0), `CARGA_CENARIOS` (`todos`), `CARGA_CORE_URL`, `CARGA_BILHETES_URL`, `CARGA_KEYCLOAK_URL`, `CARGA_CODIGOS`, `CARGA_SEMEAR`, `CARGA_IMAGEM_K6`, `CARGA_ETIQUETA` (`carga`, label `metro.testes=carga`).
