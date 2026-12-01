# Testes de sistema do ambiente de dev (#75)

Testam o ambiente real da metro-dev depois de cada deploy: os quatro serviços a correr juntos,
com as bases e o Keycloak de dev. Só fazem leituras e não fazem login.

## O que cobrem

| Ficheiro | Requisitos | O que verifica |
| --- | --- | --- |
| `test_saude.py` | RNF-12, RNF-17 | `/health` dos quatro serviços; `/version` com o SHA completo (igual ao do run no serviço publicado); `/metrics` dá 404 na porta da API dos três serviços Python (só é servido na porta interna 9000) |
| `test_core.py` | RF-01 a RF-04, RF-12 | Linhas, paragens de uma linha, uma paragem e as linhas que a servem, horário de hoje, 404 de uma linha inexistente, perturbações públicas (só `ativa`/`planeada`, sem os campos internos) |
| `test_bilhetes.py` | RF-20 | Tipos de bilhete ativos, com o preço em cêntimos inteiros |
| `test_web.py` | | A SPA em `/` e o `/config.json` com o Keycloak de dev (`:8080`) |
| `test_rnf09_recusa.py` | RNF-09 | As rotas protegidas do Core e do Bilhetes dão 401 sem token, com um `Bearer` malformado e com um token `alg: none` |

Antes dos testes, a fixture `ambiente_pronto` (`conftest.py`) espera até 90 s, com uma
tentativa a cada 3 s, que os quatro `/health` respondam `ok` e que o `/version` do serviço
publicado (`SERVICO`) tenha o SHA do run (`SHA_ESPERADO`). Se não, todos os testes falham com
a lista do que faltou. Cada pedido tem um limite de 5 s.

## Na pipeline

Job "Testes de sistema em dev" do `.github/workflows/servico.yml`, depois do `deploy-dev` e só
na `main`, no runner `[self-hosted, dev]`, com 5 min no máximo. Constrói esta pasta e corre a
imagem com `--network host` (chega a `localhost:8000` a `8003` da VM), `--read-only`,
`--tmpfs /tmp` e `--cap-drop ALL`, sem socket do Docker, sem compose e sem segredos. Uma falha
deixa vermelho o run do commit e do serviço que foi publicado.

### Concurrency

Cada `ci-cd-<serviço>.yml` tem `concurrency: { group: ci-cd-<serviço>, cancel-in-progress:
false }`: o deploy e os testes de sistema de um run não se cruzam com os de outro run do mesmo
serviço. Runs de serviços diferentes continuam a poder correr em paralelo (um commit que toca em
`deploy/dev/**` dispara os quatro), por isso um serviço pode estar a ser recriado por outro run
enquanto estes testes correm: é isso que cobrem as tentativas da `ambiente_pronto`.

Com concurrency, o GitHub guarda só um run em espera por grupo, por isso pushes seguidos no
mesmo serviço podem cancelar o run do meio ("cancelled" no Actions); fica sempre testada a
versão mais recente.

## À mão, na metro-dev

Na raiz do repositório, com o ambiente de dev a correr:

```bash
docker build -q -t metro-testes-sistema:manual tests-sistema
docker run --rm --label metro.testes=sistema --network host --read-only --tmpfs /tmp \
  --cap-drop ALL metro-testes-sistema:manual
docker rmi metro-testes-sistema:manual
```

Sem `SERVICO` e `SHA_ESPERADO`, só se espera pelos `/health`. Os URLs mudam-se com
`CORE_URL`, `BILHETES_URL`, `NOTIFICACOES_URL` e `WEB_URL` (`-e` no `docker run`), e o
Keycloak esperado no `/config.json` com `KEYCLOAK_URL_ESPERADO`. Os argumentos depois da
imagem substituem o comando, p. ex. `pytest test_core.py`.

## Limitações

- **Sem login.** Os fluxos com sessão (comprar, os meus bilhetes, escritas do staff) continuam
  nos testes manuais no portátil: `services/web/README.md`, "Testar a compra e os meus bilhetes
  no portátil". O RNF-09 só se testa pelo lado da recusa, e o 403 (token válido sem o papel)
  fica nos testes de cada serviço.
- **Só leitura.** Nenhum teste escreve: os pedidos às rotas protegidas levam corpo vazio, IDs
  que não existem e nenhuma `Idempotency-Key`, que nenhuma rota aceitaria mesmo sem a
  autenticação.
- **As Notificações ainda não têm rotas protegidas**: só entram no `/health`, no `/version` e no
  `/metrics`.
- **Testam o ambiente inteiro.** Um serviço em baixo deixa vermelho também o run de outro
  serviço que foi publicado nesse momento.
- **Mudanças só nesta pasta não disparam a pipeline**: os `ci-cd-*.yml` não têm
  `tests-sistema/**` nos `paths`. Correm no próximo run de um serviço (ou com `workflow_dispatch`).
