# 8. Evidência, métricas e análise crítica

> Responsáveis: todos. O enunciado pede: esforço de desenvolvimento, autonomia dos agentes e intervenção humana, iterações e retrabalho, defeitos e falhas de validação, resultados dos testes e da CI/CD, tarefas representativas, e onde os agentes foram eficazes, onde falharam e que práticas e mecanismos de validação ajudaram a detetar ou prevenir problemas.

## 8.1 Dados recolhidos e como

## 8.2 Esforço e autonomia dos agentes

## 8.3 Defeitos, iterações e retrabalho

## 8.4 Comportamento da pipeline

## 8.5 Tarefas representativas

## 8.6 Onde os agentes ajudaram, onde falharam, e o que funcionou

## 8.7 Limitações conhecidas de infraestrutura e operação

> [a rever pelo Diogo] Rascunho feito a partir do que está registado no repositório e nos PRs. As limitações que resultam de decisões de design (outbox, relay, `aud` do token) estão na secção 2.6.

| Limitação | Consequência | Fonte |
| --- | --- | --- |
| Segredos `PROD_*` como segredos do repositório: o plano Free não tem environments em repositórios privados | Um workflow de qualquer ramo os pode ler. Mitigado por só os três membros terem escrita e pela revisão dos PRs que mexem em `.github/workflows/`. Passam para um environment `production` quando houver environments | `deploy/prod/README.md`, "Riscos aceites" |
| Passwords passadas aos contentores como variáveis de ambiente | Visíveis em `docker inspect` a quem está no grupo `docker` da metro-prod | idem |
| Consola de administração do Keycloak (`/auth/admin`) acessível pelo nginx | Hoje só a partir da rede do DEI; tem de ser restringida antes do IP público | idem |
| Só HTTP até haver IP público e certificado | O HTTPS está preparado (`https.conf.desativado`) mas desligado | `deploy/prod/README.md`, "Ativar o HTTPS" |
| Rotação de passwords manual; `admin` do Keycloak temporário | Mudar um segredo no GitHub não muda a password na base; falta um administrador definitivo com 2FA | `deploy/prod/README.md`, "Passwords" |
| IPs das VMs ainda não fixados pelo DEI | O IP da metro-dev já mudou uma vez (era `10.17.0.189`); o `KEYCLOAK_ISSUER` da metro-dev depende dele | `deploy/dev/README.md`; PR #50 |
| A promoção recria o contentor com o mesmo nome | O serviço fica uns segundos em baixo até haver blue-green | `deploy/prod/README.md`, "Preparação do blue-green" |
| Alterações ao esquema numa base existente aplicadas à mão | O PostgreSQL só corre os scripts ao criar o volume | PR #18, PR #45; `deploy/prod/README.md`, "Alterações ao esquema numa base existente" |
| Antes de promover um Core com variáveis novas, é preciso um arranque com os SHAs em produção | Sem isso, o relay não arranca e os eventos ficam no outbox, sem o smoke test o detetar | PR #50, PR #54; `deploy/prod/README.md`, "Variáveis novas de um serviço" |
| O log de erros do nginx de produção regista o pedido completo, com a query string | Exceção conhecida à RNF-12; por isso as APIs nunca põem dados sensíveis na query string | `deploy/prod/README.md`, "Logs e diagnóstico" |
| Imagens públicas no GHCR | [a confirmar pelo Diogo: não está registado no repositório] | — |
| `%2F` nos IDs pelo nginx de produção | [a confirmar pelo Diogo: não está registado no repositório]. O que se verifica nos ficheiros: o `nginx.conf` da Web App usa o `$request_uri` para um ID com `%2F` continuar a ser um só segmento; o `rotas.conf` de produção usa `proxy_pass http://core/;` | `services/web/nginx.conf`; `deploy/prod/nginx/rotas.conf` |
