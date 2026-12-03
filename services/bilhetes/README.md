# Bilhetes

Serviço de bilhetes (tipos, compra, estados, validação). Ver o `CLAUDE.md` da raiz para a arquitetura.

## Simulador de validador (RF-36, #87)

`services/bilhetes/simulador/` gera validações para demonstração e testes. Faz o que um validador real faz: pede um token ao Keycloak (`client_credentials` no cliente `validador`) e chama `POST /validacoes` com um `Idempotency-Key` novo por pedido (o mesmo nas repetições por falha de rede). Nunca escreve na base. Só usa a biblioteca padrão (Python 3.13).

**Só dev.** Por omissão recusa qualquer URL que não seja `localhost` ou um IP privado; só `--permitir-producao` o contorna. Não está na imagem final do serviço.

### Preparar

1. O cliente `validador` tem de existir (`deploy/dev/keycloak/README.md`, "Cliente validador").
2. Um ficheiro local com os códigos dos bilhetes, um por linha, **fora do repositório** (`*.codigos` está no `.gitignore`). Os códigos são credenciais: não os pôr em issues, logs nem no ecrã.
3. O segredo do cliente na variável `VALIDADOR_CLIENT_SECRET`, sem o mostrar (na metro-dev, com o `kcadm` do contentor do Keycloak; a password de admin lê-se com `read -s`):

```bash
cd deploy/dev
read -rp  "Admin Keycloak: " KEYCLOAK_ADMIN_USER
read -rsp "Password admin: " KEYCLOAK_ADMIN_PASSWORD; echo
export KEYCLOAK_ADMIN_USER KEYCLOAK_ADMIN_PASSWORD
VALIDADOR_CLIENT_SECRET="$(docker compose exec -T -e KEYCLOAK_ADMIN_USER -e KEYCLOAK_ADMIN_PASSWORD keycloak bash -c '
  K=/opt/keycloak/bin/kcadm.sh; C=/tmp/kcadm-$$.config
  trap "rm -f $C" EXIT
  $K config credentials --config $C --server http://localhost:8080 --realm master \
    --user "$KEYCLOAK_ADMIN_USER" --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1
  ID=$($K get clients --config $C -r metroisjustabus -q clientId=validador --fields id --format csv --noquote 2>/dev/null)
  $K get clients/$ID/client-secret --config $C -r metroisjustabus --fields value --format csv --noquote 2>/dev/null
')"
export VALIDADOR_CLIENT_SECRET
unset KEYCLOAK_ADMIN_PASSWORD
```

O segredo fica só nesta shell (nunca em `echo`, `set -x` nem em ficheiros). Para o limpar: `unset VALIDADOR_CLIENT_SECRET`.

### Correr

A partir de `services/bilhetes`:

```bash
python -m simulador --codigos ~/bilhetes.codigos --recusadas 20 --ritmo 2 --duracao 120 --semente 7
```

| Opção | Significado | Por omissão |
| --- | --- | --- |
| `--codigos` | ficheiro com os códigos (linhas fora do formato ignoram-se) | nenhum |
| `--recusadas P` | percentagem de pedidos com um código inexistente (0 a 100); com 100 dispensa `--codigos` | 0 |
| `--ritmo` | pedidos por segundo (máximo 20) | 1 |
| `--duracao` | segundos | 60 |
| `--semente` | repete a mesma sequência de códigos, viagens e chaves | aleatória |
| `--url-bilhetes`, `--url-core`, `--url-keycloak` | endereços dos serviços | `http://localhost:8001`, `:8000`, `:8080` |
| `--permitir-producao` | aceita URLs que não são locais nem privados | desligado |

As viagens são as de hoje, lidas do Core público (`GET /linhas` e `GET /linhas/{id}/horario`, sem as canceladas): em cada pedido escolhe-se uma ao acaso, com a sua linha, a data de serviço e uma paragem servida, e o instante é o atual. Para ver recusas por `expirado` ou `esgotado`, o ficheiro tem de incluir bilhetes nesse estado.

A saída tem uma linha por pedido (`resultado`, `motivo`, `revalidacao`, `viagem`, `linha`), nunca o código do bilhete, e no fim um resumo (aceites, recusadas por motivo, erros). Termina com código 2 e uma mensagem clara se faltar o segredo, se o token não for obtido ou se um URL for recusado.

Testes: `tests/test_rf36_simulador.py` (HTTP simulado, sem rede).
