# Prompts


## Sessão 1 — 26/11/2026 15:14 

### 1.1 — 26/11 15:14

````text
<pasted_content id="e17e">
Lê o CLAUDE.md. Tarefa: issue #2 — acrescentar o RabbitMQ e o Keycloak ao ambiente de dev em deploy/dev/docker-compose.yml.

Requisitos:
- RabbitMQ com a interface de gestão, portas 5672 e 15672, dados num volume persistente e um healthcheck.
- Keycloak em modo de desenvolvimento, na porta 8080, com o utilizador de administração definido por variáveis de ambiente.
- Credenciais só através de variáveis no .env; acrescenta essas variáveis ao deploy/dev/.env.example com valores de exemplo (nunca valores reais).
- Usa imagens oficiais com versão fixa, nunca "latest".

Restrições:
- Não alteres os serviços core, bilhetes e core-db, nem o código em services/.
- O deploy/dev/deploy.ps1 escreve no .env só as variáveis POSTGRES_*: o docker compose não pode falhar quando as variáveis novas faltam.
- Não leias nem edites o ficheiro .env.
- Não faças commit nem push: eu reviso primeiro.

Verificação: corre "docker compose config" em deploy/dev para confirmar que o ficheiro é válido.

No fim, resume o que alteraste e o que devo testar à mão.
</pasted_content id="e17e">
````

## Sessão 2 — 27/11/2026 12:23 

### 2.1 — 27/11 12:23

````text
Lê a issue #6 e o CLAUDE.md. Quero passar o deploy de dev para a VM Linux metro-dev, que tem um runner self-hosted com a etiqueta `dev`.

1. Cria deploy/dev/deploy.sh (bash, set -euo pipefail) com exatamente o mesmo comportamento do deploy/dev/deploy.ps1. Não mudes a lógica do smoke test nem do rollback.
2. Altera .github/workflows/servico.yml para todos os jobs correrem em runs-on: [self-hosted, dev] e trocar os passos shell: cmd e shell: powershell por shell: bash. O deploy deve chamar ./deploy/dev/deploy.sh.
3. Não apagues o deploy.ps1. Não leias nem edites nenhum ficheiro .env. Não imprimas segredos.

Mostra-me primeiro o plano.
````


## Sessão 3 — 27/11/2026 15:00 
### 3.1 — 27/11 15:00

````text
Lê a issue #8 e o CLAUDE.md. Implementa o modelo de dados do Core descrito na issue: acrescenta ao script SQL em deploy/dev/init-db/ as tabelas de tipos de dia e calendário de exceções, viagens planeadas, horas previstas por paragem, perturbações, paragens não servidas e outbox, com os dados de exemplo pedidos, e atualiza app/dados.py com os mesmos dados para os testes unitários.

Regras: não alteres as tabelas linhas, paragens e linha_paragens nem os dados que já existem; não cries endpoints (ficam para as outras issues); não leias nem edites ficheiros .env; os testes atuais têm de continuar verdes.

Mostra-me primeiro o plano.
````

### 3.2 — 27/11 15:12

````text
Não. Esse texto tem a perturbação 5 duplicada (dois blocos com "id": 5) e a chave "encerrada_em" repetida no primeiro. Deve haver só uma perturbação 5, igual à do SQL (criada_em 2026-11-20 09:00). Faz a alteração ao dados.py com a ferramenta de edição normal, não com cat >> num comando bash, para eu ver o diff. Depois confirma que o dados.py tem exatamente 5 perturbações com IDs 1 a 5.
````

### 3.3 — 27/11 15:16

````text
O bloco duplicado foi da cópia que fiz do terminal, não do teu texto; o ficheiro está certo. Avança para os testes, o ruff, o pytest e a verificação do SQL no Postgres descartável.
````


## Sessão 4 — 27/11/2026 15:44 

### 4.1 — 27/11 15:44

````text
<pasted_content id="b37a">
Lê a issue #19 e o CLAUDE.md. Cria o esqueleto do serviço de Notificações seguindo exatamente a estrutura do services/bilhetes (app, tests, Dockerfile multi-stage, pyproject, requirements) e da pipeline do Core e do Bilhetes: /health, /version com APP_COMMIT_SHA, testes, ruff, ci-cd-notificacoes.yml com paths e a chamada ao servico.yml com porta 8002.

Acrescenta ao deploy/dev/docker-compose.yml o serviço notificacoes (imagem NOTIFICACOES_IMAGE, porta 8002) e uma base de dados PostgreSQL própria com volume e script de criação. A password dessa base vem de um segredo novo do GitHub, passado pelo servico.yml ao deploy.sh, que a escreve no .env. Atualiza o .env.example só com nomes de variáveis e valores de exemplo, e faz o deploy.sh aceitar o serviço notificacoes.

Regras: não leias nem edites ficheiros .env; não alteres o comportamento do Core nem do Bilhetes; nenhum segredo no código; altera ficheiros só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="b37a">
````

## Sessão 5 — 27/11/2026 17:29 

### 5.1 — 27/11 17:29

````text
<pasted_content id="61fe">
Lê a issue #21 e o CLAUDE.md. Dá ao serviço Bilhetes uma base de dados PostgreSQL própria, como foi feito para as Notificações: contentor bilhetes-db com volume e init-db-bilhetes/ com scripts idempotentes, segredo novo BILHETES_DB_PASSWORD passado pelo servico.yml ao deploy.sh, que o escreve no .env sempre que existe, e .env.example só com valores de exemplo. Cria app/repositorio.py como o do Core (base de dados quando há DATABASE_URL, dados.py quando não há), as tabelas tipos_bilhete e bilhetes da issue, e os 4 tipos do A-01, acrescentando o passe mensal ao dados.py. GET /tipos-bilhete passa a usar o repositório e só devolve os tipos ativos.

Regras: não leias nem edites ficheiros .env; o Core e as Notificações não mudam; testes atuais verdes; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="61fe">
````

## Sessão 6 — 28/11/2026 14:54 

### 6.1 — 28/11 14:54

````text
<pasted_content id="c794">
Lê a issue #22 e o CLAUDE.md. Cria a configuração do realm metroisjustabus do Keycloak como ficheiro JSON em deploy/dev/keycloak/, importado no arranque com start-dev --import-realm: papéis passageiro, staff e administrador, registo ativo com passageiro por omissão, cliente público web com PKCE e os redirect URIs da issue, papéis do realm nos tokens. Sem passwords nem segredos no ficheiro. Cria um script documentado que cria um utilizador passageiro e um staff de teste com passwords vindas de variáveis de ambiente. Explica no plano como o Keycloak vai arrancar na metro-dev e de onde vêm as credenciais de administrador lá.

Regras: não leias nem edites ficheiros .env; os outros serviços não mudam; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="c794">
````

## Sessão 7 — 28/11/2026 14:59 

### 7.1 — 28/11 14:59

````text
<pasted_content id="bf1a">
Lê a issue #22 e o CLAUDE.md. Cria a configuração do realm metroisjustabus do Keycloak como ficheiro JSON em deploy/dev/keycloak/, importado no arranque com start-dev --import-realm: papéis passageiro, staff e administrador, registo ativo com passageiro por omissão, cliente público web com PKCE e os redirect URIs da issue, papéis do realm nos tokens. Sem passwords nem segredos no ficheiro. Cria um script documentado que cria um utilizador passageiro e um staff de teste com passwords vindas de variáveis de ambiente. Explica no plano como o Keycloak vai arrancar na metro-dev e de onde vêm as credenciais de administrador lá.

Regras: não leias nem edites ficheiros .env; os outros serviços não mudam; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="bf1a">
````

## Sessão 8 — 28/11/2026 15:47

### 8.1 — 28/11 15:47

````text
<pasted_content id="06ff">
Lê a issue #23 e o CLAUDE.md. Cria services/web/ com React e Vite, ESLint e Vitest, um ecrã inicial simples pensado para 360 px, e um Dockerfile multi-stage (teste, build, final com nginx) em que o nginx responde em /health com {"status":"ok"} e em /version com {"servico":"web","commit":<APP_COMMIT_SHA>}. Cria ci-cd-web.yml (porta 8003) e acrescenta ao servico.yml inputs opcionais para os comandos de lint e testes, com ruff check . e pytest -v por omissão, para os serviços Python ficarem exatamente iguais. O deploy.sh aceita web e o docker-compose tem o serviço web na porta 8003.

Regras: não leias nem edites ficheiros .env; o comportamento das pipelines do Core, do Bilhetes e das Notificações não pode mudar; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="06ff">
````

## Sessão 9 — 28/11/2026 16:30 

### 9.1 — 28/11 16:30

````text
<pasted_content id="6bdd">
Lê a issue #34 e o CLAUDE.md. Acrescenta a medição de cobertura à pipeline: pytest-cov nos três serviços Python, com o comando de testes por omissão do servico.yml a medir a pasta app/ e a falhar abaixo de 70% (--cov-fail-under=70) e a mostrar as linhas não cobertas; na Web App, cobertura do Vitest com o mesmo limite no ci-cd-web.yml. A percentagem de cada serviço tem de aparecer no resumo do job. Mede primeiro a cobertura atual de cada serviço e diz-ma no plano.

Regras: se algum serviço ficar abaixo de 70%, a solução é acrescentar testes que verifiquem comportamento real, nunca baixar o limite, excluir ficheiros da medição ou escrever testes vazios; não leias nem edites ficheiros .env; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="6bdd">
````

## Sessão 10 — 28/11/2026 16:56 

### 10.1 — 28/11 16:56

````text
<pasted_content id="0260">
Lê a issue #35 e o CLAUDE.md. Acrescenta aos três serviços Python (Core, Bilhetes, Notificações) logs estruturados em JSON e um ID de correlação: cada pedido lê o cabeçalho X-Correlation-ID ou gera um UUID, devolve-o na resposta e inclui-o em todas as linhas de log; uma linha de acesso por pedido com o método, o caminho, o código de estado e a duração; e uma função para obter o ID atual, para o passar em chamadas a outros serviços e nas mensagens do RabbitMQ. Os logs de acesso do uvicorn em texto deixam de aparecer. Diz no plano como evitas copiar o mesmo código para os três serviços, ou porque é que copiar é aceitável aqui.

Regras: nada de dados pessoais nem segredos nos logs (tokens, passwords, emails); não leias nem edites ficheiros .env; testes atuais verdes e cobertura acima de 70%; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="0260">
````

## Sessão 11 — 28/11/2026 17:31 

### 11.1 — 28/11 17:31

````text
<pasted_content id="7d4c">
Lê as issues #36 e #32 e o CLAUDE.md. Cria o ambiente de produção na VM metro-prod (IP privado 10.17.0.186, runner [self-hosted, prod]): deploy/prod/ com o docker-compose de produção (Core, Bilhetes, Notificações e Web App com as imagens do GHCR pela etiqueta do SHA, as três bases de dados, o RabbitMQ e o Keycloak, com volumes), o nginx como única porta exposta, o .env.example e o README.

Por agora é só HTTP na porta 80: o IP público e o DNS (metroisjustabus.dei.uc.pt) foram pedidos ao DEI e chegam na próxima semana; deixa preparado o sítio onde entra o HTTPS (porta 443 e certificado), sem o ativar. Rotas no nginx: / para a Web App, /api/core/, /api/bilhetes/ e /api/notificacoes/ para os serviços, /auth/ para o Keycloak, a passar o X-Correlation-ID e os cabeçalhos X-Forwarded-*. Os destinos dos serviços num ficheiro próprio, para o blue-green da semana 3. O Keycloak em modo de produção (start), atrás do nginx, com o realm do repositório.

Os segredos de produção são segredos do repositório com o prefixo PROD_ (o plano Free não tem environments em repositórios privados). Explica no plano como é feito o primeiro arranque da produção na metro-prod com esses segredos, sem ninguém escrever passwords à mão, e lista os segredos PROD_ que tenho de criar no GitHub. Não incluas ainda o workflow de promoção dos serviços (é a issue #37).

Regras: não leias nem edites ficheiros .env; o ambiente de dev e as pipelines de dev não mudam; edições só com a ferramenta de edição; sem push nem PR.

Mostra-me primeiro o plano.
</pasted_content id="7d4c">
````

## Sessão 12 — 29/11/2026 10:44 

### 12.1 — 29/11 10:44

````text
<pasted_content id="89f4">
Issue #37: workflow "Promover para produção". Lê a issue com gh issue view 37 e o deploy/prod/README.md, o deploy/prod/arrancar.sh e o .github/workflows/arranque-prod.yml (a #36, já em produção na metro-prod). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Workflow .github/workflows/promover-prod.yml, só workflow_dispatch, com inputs servico (choice: core, bilhetes, notificacoes, web) e sha (40 hex). A aprovação manual é ser corrido à mão por um membro do grupo: reutiliza a mesma verificação do arranque-prod.yml (só Fandango29, bernardoesperanca, tomascn24-hue), sem duplicar código se der. Mesmo concurrency group do arranque (producao).
2. Promove a mesma imagem que passou no dev, pela etiqueta do SHA, sem nunca construir na VM. Antes de mexer em produção confirma que esse SHA teve um run com sucesso da pipeline ci-cd-<servico>.yml na main e que a imagem existe no GHCR.
3. Só o serviço escolhido muda: atualiza só a linha <SERVICO>_IMAGE do .env em ~/metroisjustabus-prod (de forma atómica, mantendo as permissões 600, sem nunca mostrar o .env) e recria só esse contentor (sem mexer nos outros nem nas bases).
4. Smoke test pelo nginx: /api/<servico>/health e /version com o SHA novo (para a web, /health e /version). Se falhar, rollback automático para o SHA anterior, confirmação de que o rollback ficou saudável, e o workflow falha com ::error::.
5. Histórico: cada promoção acrescenta uma linha JSON a ~/metroisjustabus-prod/historico-promocoes.jsonl (data, quem, serviço, SHA anterior, SHA novo, resultado, duração) e o mesmo resumo vai para o $GITHUB_STEP_SUMMARY. Serve para as métricas DORA do relatório.
6. O blue-green é da semana 3 (RNF-16): não o implementes, mas não feches a porta (destinos.conf continua a ser o ponto de troca).
7. Corrige também o log duplicado do nginx de produção: hoje cada pedido aparece duas vezes, uma no formato por omissão da imagem (com query string) e outra no nosso JSON. Só deve ficar a linha JSON, sem query string (RNF-12).
8. Não mudes o url_publico por omissão nem o realm: as VMs mudaram de IP (metro-prod agora 10.17.0.204) e isso fica para quando o DEI fixar os IPs. A promoção usa localhost dentro da VM.

Regras: não leias nem edites nenhum .env; docker compose config só com --env-file de um ficheiro falso no scratchpad; testes locais só com o Core e variáveis falsas; shellcheck e actionlint; README e CLAUDE.md atualizados; commits pequenos, sem push nem PR.
</pasted_content id="89f4">
````

## Sessão 13 — 29/11/2026 17:56 

### 13.1 — 29/11 17:56

````text
<pasted_content id="f6a5">
Issue #43: o RabbitMQ tem de arrancar no deploy do dev. Lê a issue, o deploy/dev/deploy.sh, o deploy/dev/docker-compose.yml, o .github/workflows/servico.yml e, como referência, o deploy/prod (a #36 fez isto em produção). Faz primeiro um plano, sem editar nada.

Requisitos:
1. O deploy.sh garante que o rabbitmq do compose de dev está a correr e saudável antes do serviço que está a fazer deploy (up -d --no-build --wait rabbitmq), sem o recriar se já estiver bem. Imagem com etiqueta exata (a mesma da produção).
2. A password vem de um novo segredo do repositório RABBITMQ_PASSWORD (já criado), passado pelo servico.yml como os outros e escrito no .env pelo deploy.sh (com chmod 600). Utilizador fixo "metro". Se o segredo faltar, a mensagem diz o nome e nunca o valor.
3. Deixa no .env e no compose de dev a variável com o URL AMQP que os serviços vão usar (sem a password aparecer em logs), para a RF-13 (#16) e as Notificações. Os serviços ainda não a usam.
4. Porta de gestão 15672 publicada só no dev (está atrás da VPN); a 5672 só se for precisa para testes a partir do portátil, justifica.
5. Verifica também se o keycloak do dev já arranca sozinho num deploy e diz-me no plano o que falta para isso, mas não o mudes nesta issue.
6. .env.example de dev atualizado com nomes e valores de exemplo. README de dev e CLAUDE.md atualizados.
7. Segue a convenção de eventos em docs/convencao-eventos.md se ela já estiver na main; se não estiver, não a cries aqui.

Regras: não leias nem edites nenhum .env; docker compose config só com --env-file de um ficheiro falso no scratchpad; shellcheck e actionlint; commits pequenos, sem push nem PR.
</pasted_content id="f6a5">
````

## Sessão 14 — 29/11/2026 18:27 

### 14.1 — 29/11 18:27

````text
<pasted_content id="9a0f">
Issue #9 (RF-03): consultar uma paragem e as linhas que a servem. Lê a issue com gh issue view 9, o CLAUDE.md, o services/core (main.py, app/dados.py, app/observabilidade.py e os testes) e o esquema em deploy/dev/init-db. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue, no serviço Core. As rotas do serviço não levam o prefixo /api/core (o nginx de produção tira-o).
2. É uma consulta pública (visitante), sem autenticação.
3. Respostas e erros em JSON e em português (p. ex. 404 quando a paragem não existe), sem expor detalhes internos nem SQL.
4. SQL com parâmetros, nunca a juntar texto; segue o padrão do app/dados.py da #8.
5. Usa os logs e o correlation_id da #35 (nada de print); não registes dados sensíveis.
6. Testes no padrão dos que já existem (tests/test_dados.py): caminho feliz, paragem inexistente e casos-limite dos critérios. A cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.
7. Atualiza a documentação da API se existir (README ou CLAUDE.md).

Regras: não leias nem edites nenhum .env; não faças compose up de todos os serviços (e2e local só com o Core); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="9a0f">
````

## Sessão 15 — 29/11/2026 18:52 
### 15.1 — 29/11 18:52

````text
<pasted_content id="c5b1">
Responde sempre em português de Portugal.

Issue #10 (RF-04): horário de uma linha para uma data. Lê a issue com gh issue view 10, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/dados.py, app/observabilidade.py e os testes, incluindo o que foi feito na #9) e o esquema em deploy/dev/init-db. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue, no serviço Core, no padrão da #9 (repositório com e sem base de dados, SQL com parâmetros). As rotas não levam o prefixo /api/core.
2. É uma consulta pública (visitante), sem autenticação.
3. Valida a data recebida: formato inválido dá 422 ou 400 em JSON e em português, sem detalhes internos. Linha inexistente e linha inativa (A-15) seguem o que a issue disser; se a issue não disser, pergunta-me.
4. Se precisares de mudar o esquema, é num script novo e idempotente (04-...), com o mesmo comando de aplicação nos READMEs; nunca alteres os scripts que já existem.
5. Usa os logs e o correlation_id da #35; nada de print.
6. Testes no padrão dos que já existem: caminho feliz, data sem viagens, data inválida, linha inexistente e os casos-limite dos critérios. A cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.

Regras: não leias nem edites nenhum .env; no e2e local só o Core e a base, sempre com -p e --env-file de um ficheiro falso no scratchpad (também no down -v); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="c5b1">
````

## Sessão 16 — 29/11/2026 19:04 

### 16.1 — 29/11 19:04

````text
<pasted_content id="5dd5">
Responde sempre em português de Portugal.

Issue #11 (RF-05): próximas passagens numa paragem. Lê a issue com gh issue view 11, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/dados.py e os testes, incluindo o que foi feito na #9 e na #10) e o esquema em deploy/dev/init-db. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue, no serviço Core, no padrão da #9 e da #10 (repositório com e sem base de dados, SQL com parâmetros, reutiliza o tipo de dia e a conversão de horas da #10 em vez de duplicar código). As rotas não levam o prefixo /api/core.
2. É uma consulta pública (visitante), sem autenticação.
3. "Agora" é a hora atual em Europe/Lisbon, numa função à parte que os testes possam substituir. Tem atenção à passagem da meia-noite (A-17): depois da meia-noite, as viagens do dia de serviço anterior com horas acima de 24:00 ainda contam; e perto da meia-noite, as primeiras viagens do dia seguinte podem ser as próximas, se a issue o pedir.
4. As perturbações (atrasos, supressões) são da #13 (RF-08): não as apliques aqui, a não ser que a issue o peça; deixa o código preparado para a #13 as acrescentar num só sítio.
5. Paragem inexistente: 404 em JSON e em português. Parâmetros inválidos (p. ex. um limite fora do intervalo, se existir): 422 em português, sem repetir o valor recebido.
6. Logs e correlation_id da #35; nada de print.
7. Testes no padrão dos que já existem: caminho feliz, várias linhas na mesma paragem, ordenação, limite, sem mais passagens no dia, passagem da meia-noite, paragem inexistente e parâmetros inválidos. Cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.
8. Se precisares de mudar o esquema, é num script novo e idempotente (04-...), com o comando de aplicação nos READMEs.

Regras: não leias nem edites nenhum .env; no e2e local só o Core e a base, sempre com -p e --env-file de um ficheiro falso no scratchpad (também no down -v); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="5dd5">
````

## Sessão 17 — 30/11/2026 09:31 

### 17.1 — 30/11 09:31

````text
<pasted_content id="b7af">
Responde sempre em português de Portugal.

Issue #12 (RF-06): detalhe e estado de uma viagem. Lê a issue com gh issue view 12, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/dados.py e os testes, incluindo o que foi feito na #9, #10 e #11) e o esquema em deploy/dev/init-db. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue, no serviço Core, no padrão da #9 a #11 (repositório com e sem base de dados, SQL com parâmetros). Reutiliza o tipo de dia, o _hora, o _instante e o fuso da #10/#11 em vez de duplicar código. As rotas não levam o prefixo /api/core.
2. É uma consulta pública (visitante), sem autenticação.
3. Se a viagem depende de uma data (o mesmo id de viagem circula em vários dias), segue o que a issue disser sobre a data e o dia de serviço (A-07, A-17); valida a data como na #10 (422 em português, sem repetir o valor).
4. O estado da viagem e das passagens: as perturbações são da #13 (RF-08). Se a issue pedir o estado já aqui, faz passar tudo pelo mesmo ponto único _aplicar_perturbacoes da #11 (ou um irmão dele, ao lado), para a #13 só mexer num sítio; não dupliques a lógica.
5. Viagem inexistente, inativa ou que não circula na data pedida: 404 em JSON e em português (se a issue disser outra coisa, segue a issue; se não for claro, pergunta-me).
6. Logs e correlation_id da #35; nada de print.
7. Testes no padrão dos que já existem: caminho feliz, viagem depois da meia-noite, viagem inexistente, inativa, data inválida, data em que a viagem não circula e os casos-limite dos critérios. A cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.
8. Se precisares de mudar o esquema, é num script novo e idempotente (04-...), com o comando de aplicação nos READMEs.

Regras: não leias nem edites nenhum .env; no e2e local só o Core e a base, sempre com -p e --env-file de um ficheiro falso no scratchpad (também no down -v); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="b7af">
````

## Sessão 18 — 30/11/2026 09:45 

### 18.1 — 30/11 09:45

````text
<pasted_content id="b22c">
Responde sempre em português de Portugal.

Issue #13 (RF-08): horários e viagens refletem as perturbações ativas. Lê a issue com gh issue view 13, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/dados.py e os testes das #9 a #12), o esquema das perturbações em deploy/dev/init-db/02-horarios-perturbacoes.sql e os pressupostos A-xx que a issue citar. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue. As perturbações entram só pelos pontos únicos que já existem: _aplicar_perturbacoes (passagens do RF-05) e _estado_viagem (viagem do RF-06). Se a issue pedir que o horário do RF-04 também reflita as perturbações, faz passar o RF-04 pela mesma lógica; a regra de "que perturbação afeta que viagem/passagem e como" tem de existir num só sítio, usado pelos três endpoints.
2. Uma perturbação conta se estiver ativa no instante da passagem/viagem (o período de vigência cobre esse instante, usando o _instante e o fuso de Lisboa, com o dia de serviço e o A-17 bem tratados); as encerradas e as planeadas para outro período não contam. Se a issue ou os pressupostos não forem claros sobre o âmbito (linha, viagem, paragem, rede inteira no período) ou sobre o que fazer quando há várias perturbações na mesma viagem, pergunta-me antes de decidir.
3. Os estados e os efeitos (atrasada com as horas somadas, cancelada/suprimida, desviada com paragens não servidas, ou o que a issue definir) seguem a issue; os testes das #9 a #12 que usam viagens sem perturbações têm de continuar a passar sem alterações.
4. As perturbações são lidas uma vez por pedido (não uma consulta por passagem), com SQL com parâmetros; no modo sem base de dados usa dados.py.
5. Logs e correlation_id da #35; nada de print.
6. Testes: cada tipo de perturbação em cada um dos endpoints afetados, perturbação no limite do período (início e fim), perturbação planeada no futuro que ainda não conta, encerrada que já não conta, várias perturbações na mesma viagem, passagem depois da meia-noite com perturbação, e a passagem atrasada que volta a entrar nas próximas passagens. A cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.
7. Se precisares de mudar o esquema, é num script novo e idempotente (04-...), com o comando de aplicação nos READMEs.

Regras: não leias nem edites nenhum .env; no e2e local só o Core e a base, sempre com -p e --env-file de um ficheiro falso no scratchpad (também no down -v); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="b22c">
````

### 18.2 — 30/11 10:09

````text
Corrige o ponto 1: uma viagem cancelada não mostra atraso_minutos nem horas ajustadas (a viagem não se realiza), nos três endpoints, aplicado dentro da regra única (_efeito ou _aplicar_efeito), não em cada endpoint. Desviada + atrasada continua a combinar como está. Acrescenta um teste para cancelada + atraso em cada endpoint e atualiza o teste que hoje espera o atraso numa cancelada, se existir (diz-me qual). Ruff e pytest no contentor; commit local, sem push.
````

## Sessão 19 — 30/11/2026 10:19 

### 19.1 — 30/11 10:19

````text
<pasted_content id="cc83">
Responde sempre em português de Portugal.

Issue #14 (RF-10 e RF-11): o staff regista, altera e encerra perturbações. Lê a issue com gh issue view 14, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/dados.py, app/observabilidade.py e os testes das #9 a #13), o esquema das perturbações em deploy/dev/init-db/02-horarios-perturbacoes.sql, o realm em deploy/dev/keycloak/realm-metroisjustabus.json e o docs/convencao-eventos.md. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Endpoints de escrita no Core segundo os critérios da issue (registar, alterar, encerrar). As rotas não levam o prefixo /api/core.
2. Autenticação e autorização (é a primeira rota protegida do projeto, fica reutilizável numa dependência do FastAPI):
   - token JWT do Keycloak no cabeçalho Authorization: Bearer; validar a assinatura só com RS256 pelas chaves do JWKS do realm (com cache e renovação quando aparece um kid desconhecido), e recusar alg none/HS*;
   - validar exp, nbf/iat com uma pequena tolerância, iss (issuer configurável por variável de ambiente, porque o URL público do Keycloak não é o mesmo que o URL interno de onde o Core vai buscar o JWKS) e o cliente/audiência que o realm usa;
   - papel staff em realm_access.roles (confirma o nome exato no realm); sem token ou token inválido → 401; token válido sem o papel → 403; mensagens em português, sem dizer porque é que o token falhou;
   - nunca registar o token nem cabeçalhos nos logs; no log de audito

````

## Sessão 20 — 30/11/2026 11:03 

### 20.1 — 30/11 11:03

````text
<pasted_content id="ae0a">
Responde sempre em português de Portugal.

Issue #15 (RF-12): consultar perturbações ativas e planeadas. Lê a issue com gh issue view 15, o CLAUDE.md, o services/core (main.py, app/repositorio.py, app/perturbacoes.py, app/dados.py e os testes das #9 a #14) e o esquema das perturbações em deploy/dev/init-db/02-horarios-perturbacoes.sql. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue no Core. As rotas não levam o prefixo /api/core.
2. É uma consulta pública (visitante), sem autenticação. Não exponhas dados internos do staff (p. ex. o sub de quem registou) nem campos que a issue não peça; reutiliza a representação da #14 só se fizer sentido para o público, senão faz uma representação pública própria.
3. "Ativa" e "planeada" têm de usar a mesma regra de vigência da #13 (início ≤ agora < fim efetivo, com o fim efetivo = o menor entre fim previsto e encerramento, no fuso de Lisboa); não dupliques a regra: se for preciso, extrai-a para um só sítio usado pela #13 e pela #15. As encerradas não aparecem.
4. Filtros e parâmetros que a issue pedir (p. ex. por linha ou paragem, ativas vs planeadas, a partir de quando), validados como nas #10/#11: 422 em português, sem repetir o valor recebido; o "agora" vem de uma função que os testes possam substituir.
5. Ordem estável e documentada (p. ex. por início e depois id). Se a issue pedir paginação ou limite, valida-o como na #11.
6. Lê as perturbações numa só consulta com SQL com parâmetros (sem N+1 para as paragens não servidas); no modo sem base de dados usa dados.py.
7. Logs e correlation_id da #35; nada de print.
8. Testes no padrão dos que já existem: ativas, planeadas, encerradas que não aparecem, limites do período (início e fim), cada filtro, parâmetros inválidos, sem token (pública), que não aparecem campos internos, e que uma perturbação registada/encerrada pela #14 aparece/desaparece logo. A cobertura do Core não pode baixar dos 70%; não apagues nem enfraqueças testes.
9. Se precisares de mudar o esquema, é num script novo e idempotente (04-...), com o comando de aplicação nos READMEs.

Regras: não leias nem edites nenhum .env; no e2e local só o Core e a base, sempre com -p e --env-file de um ficheiro falso no scratchpad (também no down -v); ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="ae0a">
````

## Sessão 21 — 30/11/2026 11:22 

### 21.1 — 30/11 11:22

````text
<pasted_content id="3ceb">
Responde sempre em português de Portugal.

Issue #52: testes de integração do Core com o PostgreSQL real. Lê a issue, o CLAUDE.md, o services/core (app/ e tests/), o deploy/dev/init-db, o services/core/Dockerfile, o .github/workflows/servico.yml e o ci-cd-core.yml. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Testes em services/core/tests/integracao/, com um marcador pytest (p. ex. integracao) que os salta quando não há a variável com o URL da base de testes; os testes unitários atuais continuam a correr sem base e não mudam.
2. Cada teste corre contra uma base criada do zero com os scripts de deploy/dev/init-db por ordem (01, 02, 03...), para provar também que os scripts funcionam numa base vazia; isolamento entre testes (transação com rollback, ou base/esquema recriado), sem depender da ordem.
3. Cobrem os ramos SQL das RF-03 a RF-12: as consultas públicas com os dados de exemplo e com dados acrescentados nos testes, as escritas do staff (registar, alterar, encerrar, FOR UPDATE, paragens não servidas, idempotência do encerrar) e o efeito das perturbações nas consultas; comparam o modo com base com o modo em memória nos casos em que os dois devem dar o mesmo resultado.
4. Na pipeline: só o Core corre estes testes. O PostgreSQL de testes arranca no job de testes (service container do GitHub Actions ou docker run com nome e rede próprios), com imagem de etiqueta exata (a mesma de dev), password descartável gerada no próprio job (nunca um segredo do repositório nem o .env), porta não fixa para não colidir com o core-db do dev na mesma VM, e é sempre removido no fim (também quando falha). Os outros serviços não mudam de comportamento; se mexeres no servico.yml, a alteração é opcional por input e os outros pipelines continuam iguais.
5. A cobertura medida na pipeline passa a incluir os testes de integração no Core; o limite de 70% mantém-se.
6. Localmente: um comando documentado (README do Core ou CLAUDE.md) para correr os testes de integração com um contentor PostgreSQL descartável, com -p/nome próprio e sem tocar em nenhum .env.

Regras: não leias nem edites nenhum .env; não uses segredos do repositório; contentores de teste sempre com nome/projeto próprio e removidos no fim (down -v só com -p explícito); ruff e pytest a passar; actionlint se mexeres em workflows; commits pequenos, sem push nem PR.
</pasted_content id="3ceb">
````

## Sessão 22 — 30/11/2026 12:00 

### 22.1 — 30/11 12:00

````text
<pasted_content id="8ed3">
Responde sempre em português de Portugal.

Issue #16 (RF-13): evento PerturbaçãoAlterada pelo padrão outbox. Lê a issue com gh issue view 16, o docs/convencao-eventos.md (é obrigatório segui-lo), o CLAUDE.md, o services/core (app/, tests/ e tests/integracao/), a tabela do outbox em deploy/dev/init-db, o deploy/dev/docker-compose.yml (RABBITMQ_URL), o deploy/prod/docker-compose.yml e o .github/workflows/servico.yml (a parte do PostgreSQL de testes da #52). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Escrita no outbox no ponto único _depois_de_escrever da #14, dentro da mesma transação da perturbação: uma linha por escrita (registada, alterada, encerrada; nada no encerrar idempotente), com o envelope da convenção (id_evento uuid4, tipo, versao, ocorrido_em, origem, correlation_id do pedido via obter_correlation_id(), dados). Se faltar alguma coluna à tabela do outbox, script novo e idempotente (04-...) com o comando de aplicação nos READMEs.
2. Relay que publica o outbox no RabbitMQ: exchange metro.eventos (topic, durável, declarada de forma idempotente), routing key core.perturbacao.alterada, mensagens persistentes, content_type JSON, message_id = id_evento, correlation_id e type nas propriedades AMQP; publisher confirms; só marca a linha como publicada depois da confirmação (entrega pelo menos uma vez). Pega nas linhas com FOR UPDATE SKIP LOCKED, para ser seguro com mais de uma instância do Core (blue-green da semana 3). O relay corre de

````

## Sessão 23 — 30/11/2026 16:41 

### 23.1 — 30/11 16:41

````text
<pasted_content id="e494">
Responde sempre em português de Portugal.

Issue #55: páginas públicas da Web App. Lê a issue, o CLAUDE.md, a especificação dos requisitos e pressupostos que estiver no repositório (RF-01 a RF-06, RF-08, RF-12, A-xx e os RNF de usabilidade/acessibilidade), o services/web inteiro (package.json, vite.config.js, nginx.conf, Dockerfile, src/ e testes), as rotas do Core em services/core/app/main.py, o deploy/dev/docker-compose.yml e o deploy/prod/nginx. Vê também as issues abertas do Tomás (gh issue list) para não fazer nada que seja dele (bilhetes) nem criar conflitos na estrutura da Web App. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Páginas públicas, em português: lista de linhas; uma linha com as suas paragens e o horário para uma data (por omissão hoje, em Lisboa); uma paragem com as linhas que a servem e as próximas passagens; o detalhe de uma viagem; a lista de perturbações ativas e planeadas com os filtros por linha e paragem. Os estados (atrasada, cancelada, desviada, paragem não servida) têm de ser visíveis e claros, não só pela cor.
2. Sem CORS: a Web App chama sempre caminhos relativos /api/core/... Em npm run dev, o proxy do Vite reencaminha para o Core local; na metro-dev, o nginx.conf do contentor da Web App reencaminha /api/core/ para o core (sem falhar o arranque se o core não existir: resolver do Docker e variável, como no nginx de produção); na produção não muda nada, porque o nginx da frente já o faz (confirma). O Core nã

````

## Sessão 24 — 30/11/2026 17:32 

### 24.1 — 30/11 17:32

````text
<pasted_content id="bcdf">
Responde sempre em português de Portugal.

Tarefa: começar a parte 2 do relatório (design: arquitetura, modelos de dados e interfaces). Primeiro procura no repositório o relatório das metas anteriores (docs/, relatorio*, *.md, *.tex) e a especificação dos requisitos e pressupostos; se existir, segue a mesma estrutura, estilo e numeração; se não existir, cria docs/relatorio/parte2-design.md. Lê também o CLAUDE.md, docs/convencao-eventos.md, deploy/dev, deploy/prod (README e compose), deploy/dev/init-db, services/*/app e as issues/PRs fechados das #9 a #16, #52 e #55 (gh issue view / gh pr list --state merged). Faz primeiro um plano com o índice, sem editar nada.

Conteúdo (só factos que estão no repositório; nada inventado):
1. Arquitetura: componentes (Web App, nginx, Core, Bilhetes, Notificações, uma base PostgreSQL por serviço, RabbitMQ, Keycloak), o que comunica com quê e porquê (síncrono por HTTP através do nginx, assíncrono por eventos com outbox e relay), ambientes de dev e de produção, pipeline de CI/CD (testes, imagem por SHA, deploy em dev, promoção manual para produção com smoke test e rollback). Diagrama em Mermaid.
2. Modelos de dados: o esquema real do Core (rede, horários, calendário, perturbações, paragens não servidas, outbox) com um diagrama ER em Mermaid e uma tabela por entidade; regras como "as linhas não se apagam, desativam-se" (A-15). Do Bilhetes e das Notificações, só o que já existe no repositório, marcado como da responsabilidade do colega respetivo.
3. Interfaces: tabela dos endpoints do Core (método, caminho, acesso público/staff, RF, respostas e códigos de erro); o evento PerturbacaoAlterada (exchange, routing key, envelope, garantias) segundo a convenção; a autenticação (RNF-09: JWT do Keycloak, RS256, papel staff, 401/403/503).
4. Decisões de design e pressupostos tomados durante a implementação, cada um com o porquê: dia de serviço e viagens depois da meia-noite (A-17); âmbito periodo = toda a rede (A-23); a perturbação conta no instante de partida da viagem; várias perturbações (prioridade, maior atraso, união das não servidas); viagem cancelada sem atraso nem paragens não servidas; periodo e viagens nos filtros do RF-12; ID inexistente dá lista vazia; relay dentro do Core com SKIP LOCKED e sem mandatory; Web App sem CORS; data_servico nas próximas passagens. Procura nas PRs e issues a justificação exata de cada um; se não encontrares, marca [a confirmar].
5. Limitações e trabalho futuro que estão registados (p. ex. limpeza do outbox, imagens públicas no GHCR, segredos PROD_ sem environments no plano Free, IPs por DHCP à espera do DEI, %2F no nginx de produção).

Regras: onde faltar informação ou for opinião do grupo, escreve [a completar pelo Bernardo] em vez de inventar; não copies código longo (referencia ficheiros); não leias nem edites nenhum .env; commits pequenos, sem push nem PR.
</pasted_content id="bcdf">
````

## Sessão 25 — 30/11/2026 18:11 

### 25.1 — 30/11 18:11

````text
<pasted_content id="a899">
Responde sempre em português de Portugal.

Issue #24 (RF-51 e RNF-09): validação do token JWT e papéis nos serviços. Lê a issue com gh issue view 24, o CLAUDE.md (secção da autenticação), o services/core/app/autenticacao.py e os seus testes (tests/test_autenticacao.py, tests/tokens.py, tests/conftest.py), o services/bilhetes e o services/notificacoes inteiros, o realm em deploy/dev/keycloak/realm-metroisjustabus.json e os docker-compose de dev e de produção. Faz primeiro um plano, sem editar nada.

Requisitos:
1. O Core já valida os tokens (feito na #14). Não escrevas uma implementação nova: leva o mesmo autenticacao.py para o Bilhetes e para as Notificações como cópia idêntica, no mesmo padrão do observabilidade.py (#35), com os mesmos testes de segurança adaptados a cada serviço (alg none, HS256 com a chave pública, outra chave, expirado, nbf, issuer, azp, typ, kid desconhecido, JWKS indisponível, 401/403/503, token nunca nos logs). Se precisares de mudar alguma coisa no autenticacao.py, muda nos três ao mesmo tempo e explica porquê.
2. Acrescenta uma verificação automática de que as cópias são iguais (p. ex. um passo na pipeline ou um script que compara os ficheiros), para não divergirem com o tempo; propõe a forma mais simples.
3. Papéis: confirma no realm os nomes exatos (passageiro, staff, administrador) e o que a issue pede para cada serviço; o passageiro_id do Bilhetes é o sub do token. Não cries ainda as rotas protegidas das outras issues (#25 a #28): só a dependência, pronta a usar, e uma rota de teste se a issue a pedir.
4. Variáveis KEYCLOAK_ISSUER, KEYCLOAK_JWKS_URL e KEYCLOAK_CLIENTE no Bilhetes e nas Notificações, nos compose de dev e de produção e nos .env.example (só URLs e nomes, sem segredos), iguais às do Core. PyJWT[crypto] e cryptography com as mesmas versões do Core.
5. As rotas públicas que já existem (p. ex. GET /tipos-bilhete) continuam públicas e com o mesmo resultado.
6. Atualiza o CLAUDE.md: a autenticação é a mesma nos três serviços, com a regra de mudar as cópias em conjunto.

Regras: não leias nem edites nenhum .env; não arranques o Keycloak nem uses credenciais de admin; verificação local só em projetos de teste com -p e --env-file de um ficheiro falso, nunca no meu projeto de dev local; ruff e pytest a passar em cada serviço (cobertura ≥ 70%); actionlint se mexeres em workflows; commits pequenos, sem push nem PR.
</pasted_content id="a899">
````

## Sessão 26 — 30/11/2026 19:22 

### 26.1 — 30/11 19:22

````text
<pasted_content id="4607">
Responde sempre em português de Portugal.

Issue #25 (RF-21): o staff gere os tipos de bilhete. Lê a issue com gh issue view 25, a especificação (RF-20, RF-21, A-01, A-15 e os pressupostos sobre preços e validade), o CLAUDE.md, o services/bilhetes inteiro (app/, tests/), o deploy/dev/init-db-bilhetes e, como referência de padrão, o que o Core fez na #14 para as escritas do staff (services/core/app/perturbacoes.py, as funções de escrita em repositorio.py e os testes test_rf10_rf11_*). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue no Bilhetes. As rotas não levam o prefixo /api/bilhetes.
2. Só o papel staff, com a dependência exigir_papel("staff") da #24 (sem a alterar); sem token 401, sem o papel 403. O GET /tipos-bilhete continua público e só com os tipos ativos (confirma o que a issue diz sobre o staff ver também os inativos).
3. Os tipos nunca se apagam, desativam-se (A-15). Alterar o preço ou as condições de um tipo não muda os bilhetes já comprados (o preço pago está no bilhete); confirma que o esquema o garante.
4. Validação com 422 em português, sem repetir os valores recebidos: preço em cêntimos inteiros e positivos; validade_tipo minutos (com validade_minutos > 0) ou mes_civil (sem minutos); viagens vazio (ilimitadas) ou inteiro positivo; nome obrigatório; código/ID com formato válido e único (409 se já existir); campos desconhecidos recusados; tipo inexistente → 404. Segue o padrão de validação e de mensagens do Core (#14).
5. Escrita numa transação, com SQL com parâmetros e FOR UPDATE nas alterações; se o Bilhetes tiver um modo em memória, as mesmas regras nos dois modos. Log de auditoria com o sub, a ação e o id do tipo (com o correlation_id); nunca o token.
6. Se precisares de mudar o esquema, é num script novo e idempotente em deploy/dev/init-db-bilhetes (02-...), com o comando de aplicação numa base existente no deploy/dev/README.md e no deploy/prod/README.md (como o 03 do Core na #9).
7. Testes no padrão do Core: 401/403 com tokens gerados nos testes, cada regra de validação, 404, 409, desativar, desativado deixa de aparecer no GET público, alterar o preço não muda um bilhete já comprado, e a auditoria sem o token. A cobertura do Bilhetes não pode baixar dos 70%; não apagues nem enfraqueças testes.

Regras: não leias nem edites nenhum .env; não arranques o Keycloak nem uses credenciais; verificação local só em projetos de teste com -p e --env-file de um ficheiro falso, nunca no meu projeto de dev local; não alteres as cópias partilhadas (autenticacao.py, observabilidade.py) sem mudar as três; ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="4607">
````

## Sessão 27 — 30/11/2026 19:51 

### 27.1 — 30/11 19:51

````text
<pasted_content id="3c63">
Responde sempre em português de Portugal.

Issue #26 (RF-22 e RF-23): compra de bilhete com chave de idempotência. Lê a issue com gh issue view 26, a especificação (RF-22 a RF-26, A-01, A-24/A-25 e os pressupostos sobre pagamento e validade), o CLAUDE.md, o services/bilhetes inteiro (incluindo o que a #25 fez: tipos_bilhete.py, repositorio.py, testes e tests/integracao), o deploy/dev/init-db-bilhetes e, como referência, as escritas do Core (#14) e o ponto do outbox (_depois_de_escrever, #16). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue. A rota não leva o prefixo /api/bilhetes. Só o papel passageiro (exigir_papel da #24, sem a alterar); o passageiro_id é o sub do token, nunca um valor enviado no corpo.
2. Idempotência (RF-23): a chave vem como a issue disser (cabeçalho ou corpo); a mesma chave do mesmo passageiro com o mesmo pedido devolve o mesmo bilhete, sem criar outro; a mesma chave com um pedido diferente dá erro claro; chaves de passageiros diferentes não colidem. Tem de aguentar dois pedidos iguais ao mesmo tempo (a restrição UNIQUE do esquema e INSERT ... ON CONFLICT, sem erro 500). Valida o formato da chave.
3. Só se compram tipos ativos (a #25 anotou isto no CLAUDE.md); tipo inexistente ou inativo dá erro em português, sem repetir o valor recebido. O preço pago é o preço do tipo no momento da compra.
4. O código único do bilhete e o estado inicial: segue o que a issue e a #27 dizem (se a geração do código for da #27, deixa-a num só sítio que a #27 possa completar). Se gerares códigos, usa o módulo secrets, nunca random, e trata a colisão.
5. Pagamento: segue os pressupostos da especificação (se for simulado, diz como); não inventes um meio de pagamento.
6. Escrita numa transação, com SQL com parâmetros. Deixa um ponto único dentro dessa transação onde a #59 vai escrever o BilheteEmitido no outbox (como o _depois_de_escrever do Core), sem o implementar aqui. Auditoria com o sub, a ação e o id do bilhete (com o correlation_id); nunca o token.
7. Se precisares de mudar o esquema, script novo e idempotente (03-...) em deploy/dev/init-db-bilhetes, com o comando de aplicação nos READMEs.
8. Testes unitários e de integração (na base de testes da #25): compra, repetição idempotente, mesma chave com pedido diferente, dois passageiros com a mesma chave, dois pedidos iguais em paralelo contra o PostgreSQL real (só um bilhete), tipo inativo e inexistente, 401/403, preço pago congelado, e o ponto do outbox chamado uma vez por compra nova e nenhuma na repetição. Cobertura ≥ 70%; não apagues nem enfraqueças testes.

Regras: não leias nem edites nenhum .env; não arranques o Keycloak nem uses credenciais; verificação local só em projetos de teste com -p e --env-file de um ficheiro falso, nunca no meu projeto de dev local; não alteres as cópias partilhadas; ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="3c63">
````

## Sessão 38 — 30/11/2026 20:36 

### 38.1 — 30/11 20:36

````text
<pasted_content id="46fb">
Responde sempre em português de Portugal.

Issue #27 (RF-25 e RF-26): estado e código único do bilhete. Lê a issue com gh issue view 27, a especificação (RF-22 a RF-26, RF-30 e seguintes sobre validação, A-01, A-10, A-11, A-17 e os pressupostos sobre validade), o relatório da M2 se estiver no repositório (docs/), o CLAUDE.md e o services/bilhetes inteiro (incluindo app/bilhetes.py, app/compra.py e o repositorio.comprar_bilhete da #26). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue no Bilhetes, completando os pontos que a #26 deixou em app/bilhetes.py (código e estado), sem os duplicar.
2. Estados (emitido, ativo, esgotado, expirado): diz no plano, com a fonte, o que faz um bilhete mudar de estado e se o estado é guardado ou calculado no momento da consulta; o "agora" vem de uma função que os testes possam substituir, em hora de Lisboa (A-17).
3. Validade de cada tipo (simples, diário, 10 viagens, mensal): quando começa (compra ou primeira validação) e quanto dura. Procura na especificação e no relatório da M2; o que não estiver escrito, pergunta-me antes de decidir (tenho como pressupostos em aberto: o mensal vale no mês civil da primeira validação; o simples 60 minutos; o de 10 viagens 30 dias), e assinala os pressupostos novos para a parte 1 do relatório.
4. Código único (RF-26, A-11): segue o formato que a especificação pedir para o QR; continua a vir de secrets, único na base, e nunca nos logs.
5. Se a validação (RF-30 e seguintes) não for desta issue, não a implementes: deixa só o que a issue pede e um ponto claro onde a validação vai mudar o estado.
6. Se precisares de mudar o esquema, script novo e idempotente (03-...) em deploy/dev/init-db-bilhetes, com o comando de aplicação nos READMEs.
7. Testes unitários e de integração: cada transição de estado, os limites de tempo (início, fim, mês civil incluindo meses de 28/29/30/31 dias e a mudança de hora), código único e com o formato certo, e o estado nas respostas da compra. Cobertura ≥ 70%; não apagues nem enfraqueças testes; testes de concorrência, se houver, com o padrão da #52.

Regras: não leias nem edites nenhum .env; não arranques o Keycloak nem uses credenciais; verificação local só em projetos de teste com -p e --env-file de um ficheiro falso, nunca no meu projeto de dev local; não alteres as cópias partilhadas; ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="46fb">
````

## Sessão 29 — 30/11/2026 21:02 

### 29.1 — 30/11 21:02

````text
<pasted_content id="9997">
Responde sempre em português de Portugal.

Issue #28 (RF-24): os meus bilhetes. Lê a issue com gh issue view 28, a especificação (RF-24 a RF-26, A-11, A-19 e os pressupostos A-24 a A-27 que ficaram no CLAUDE.md), o CLAUDE.md e o services/bilhetes inteiro (incluindo bilhetes.calcular_estado, bilhetes.agora e a representação da #26/#27). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Implementa exatamente os critérios de aceitação da issue no Bilhetes. As rotas não levam o prefixo /api/bilhetes. Só o papel passageiro; o passageiro só vê os seus bilhetes (filtrados pelo sub do token, nunca por um parâmetro); pedir o bilhete de outro passageiro dá 404 (e não 403), para não revelar que existe.
2. O estado vem sempre de bilhetes.calcular_estado com bilhetes.agora() (nunca da coluna estado); a resposta inclui o que a issue pedir (tipo, estado, viagens restantes, início e fim da validade em hora de Lisboa, o código para o QR, o preço pago). Se a issue pedir filtros (p. ex. só ativos) ou ordem, valida-os como no Core (422 em português, sem repetir o valor).
3. Leitura numa só consulta com SQL com parâmetros (sem N+1 para o tipo); paginação ou limite se a issue o pedir.
4. O código do bilhete pode aparecer na resposta ao dono, mas nunca nos logs. Log da consulta só com o sub e a contagem.
5. Testes unitários e de integração: lista vazia, vários bilhetes com estados diferentes (com o relógio fixo), isolamento entre dois passageiros (um não vê os do outro, nem por ID), 401/403, a ordem, o bilhete expirado a aparecer como expirado sem nada ser escrito na base, e que a resposta não traz o passageiro_id nem a chave de idempotência. Cobertura ≥ 70%; não apagues nem enfraqueças testes.
6. Se precisares de mudar o esquema (p. ex. um índice por passageiro_id), script novo e idempotente (04-...) com o comando de aplicação nos READMEs, e diz-me se é seguro aplicá-lo antes do merge.

Regras: não leias nem edites nenhum .env; não arranques o Keycloak nem uses credenciais; verificação local só em projetos de teste com -p e --env-file de um ficheiro falso, nunca no meu projeto de dev local; não alteres as cópias partilhadas; ruff e pytest a passar; commits pequenos, sem push nem PR.
</pasted_content id="9997">
````

## Sessão 30 — 30/11/2026 21:21 

### 30.1 — 30/11 21:21

````text
<pasted_content id="9cfc">
Responde sempre em português de Portugal.

Issue #59: evento BilheteEmitido pelo padrão outbox no Bilhetes. Lê a issue com gh issue view 59, o docs/convencao-eventos.md (obrigatório), o CLAUDE.md (secções do outbox, do relay e das cópias partilhadas), o services/core/app/eventos.py, o services/core/app/relay.py e os seus testes (unitários e de integração com o RabbitMQ), a tabela outbox do Core em deploy/dev/init-db/02-horarios-perturbacoes.sql, o scripts/verificar-copias.sh, o services/bilhetes inteiro (incluindo repositorio._depois_de_emitir da #26), os docker-compose de dev e de produção e o .github/workflows/servico.yml. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Reutiliza o que o Core já tem, sem duas implementações diferentes do mesmo mecanismo: se o relay.py do Core puder ser genérico (a mesma tabela outbox, o mesmo envelope, as mesmas garantias), propõe torná-lo uma cópia partilhada nos dois serviços, verificada pelo verificar-copias.sh, com as alterações feitas nos dois ao mesmo tempo e os testes do Core a continuar verdes; o que for específico de cada serviço (o tipo do evento, a routing key, os dados) fica fora da cópia. Se não der, explica porquê e qual é a alternativa.
2. Escrita no outbox no ponto único _depois_de_emitir, na mesma transação da compra; só nas compras novas (nunca na repetição idempotente nem no pagamento falhado). Envelope da convenção; routing key bilhetes.bilhete.emitido; o correlation_id do pedido.
3. Da

````

## Sessão 31 — 01/12/2026 09:53 

### 31.1 — 01/12 09:53

````text
<pasted_content id="9d49">
Responde sempre em português de Portugal.

Issue #29 (RF-50): criar conta de passageiro e entrar na Web App. Lê a issue com gh issue view 29, a especificação (RF-50, RF-51, RNF-09, A-18, A-19, A-22), o CLAUDE.md (autenticação e Web App), o services/web inteiro (a base da #55: rotas.jsx, api/cliente.js com o ponto de extensão para cabeçalhos, Layout, README), o realm em deploy/dev/keycloak/realm-metroisjustabus.json, o deploy/dev/keycloak/README.md, o deploy/prod (nginx com /auth/, arrancar.sh que gera o realm de produção) e o services/core/app/autenticacao.py (o que os serviços exigem do token: iss, azp, typ, papéis). Faz primeiro um plano, sem editar nada.

Requisitos:
1. Login com o Keycloak pelo fluxo Authorization Code com PKCE (S256), com o cliente público web do realm; nada de password na Web App nem de implicit flow. Propõe a biblioteca (p. ex. keycloak-js na versão compatível com o Keycloak 26.4.7, ou outra oficial e mantida), com versão fixa, e justifica.
2. Criar conta (RF-50): pela página de registo do próprio Keycloak (confirma no realm que o registo está ativo e que o papel por omissão é passageiro); a Web App só leva o utilizador para lá e de volta.
3. Tokens: só em memória (nada em localStorage nem sessionStorage); renovação antes de expirar; ao recarregar a página, recuperar a sessão sem pedir de novo a password (p. ex. check-sso silencioso), se a biblioteca o permitir de forma segura; sair termina a sessão no Keycloak e limpa a memó


````

## Sessão 32 — 01/12/2026 11:50 

### 32.1 — 01/12 11:50

````text
<pasted_content id="3e6c">
Responde sempre em português de Portugal.

Issue #61: Web App, comprar bilhete e os meus bilhetes. Lê a issue com gh issue view 61, a especificação (RF-20, RF-22 a RF-26, A-01, A-10, A-11, RNF-19 e os de usabilidade/acessibilidade), o CLAUDE.md, o services/web inteiro (a base da #55 e o login da #29: rotas.jsx, api/cliente.js, RotaProtegida, Sessao, Estados, Etiquetas, Hora, README), as rotas do Bilhetes em services/bilhetes/app/main.py (GET /tipos-bilhete, POST /bilhetes com Idempotency-Key, GET /bilhetes/meus, GET /bilhetes/{id}) e as respostas e erros que devolvem, o deploy/prod/nginx (rotas /api/bilhetes/) e o services/web/nginx.conf. Faz primeiro um plano, sem editar nada.

Requisitos:
1. Chamar o Bilhetes sempre por caminhos relativos /api/bilhetes/..., sem CORS: acrescenta o /api/bilhetes/ ao proxy do Vite (BILHETES_URL, por omissão http://localhost:8001) e ao nginx do contentor da Web App (resolver do Docker e variável, como o /api/core/, sem falhar o arranque se o bilhetes não existir); confirma que o nginx de produção já encaminha /api/bilhetes/.
2. Página pública dos tipos de bilhete (RF-20): nome, preço em euros (a partir dos cêntimos, formato pt-PT), validade e condições.
3. Comprar (RF-22, RF-23), só para o papel passageiro (RotaProtegida da #29): escolher o tipo e confirmar; a chave de idempotência é gerada no browser (crypto.randomUUID) uma vez por tentativa de compra e reutilizada se o pedido falhar por rede ou tempo e o utilizador 

[… 2027 caracteres omitidos (log ou texto colado) …]
````


## Sessão 33 — 01/12/2026 13:42 
### 33.1 — 01/12 13:42

````text
<pasted_content id="4edf">
Issue #NN: parte 4 do relatório, "Processo com agentes" (ferramentas, CLAUDE.md, tarefas delegadas). Autor: Tomás.

PASSO 1, só leitura (não edites nada):
- encontra em docs/relatorio/ o ficheiro ou o lugar da parte 4 e vê como as outras partes estão escritas (estilo, títulos, como citam código e issues; usa a 02-design.md como modelo);
- procura o enunciado ou a grelha de avaliação no repositório e diz-me o que pedem exatamente para esta parte. Se não os encontrares, diz-mo, não adivinhes;
- faz o inventário das fontes de evidência: CLAUDE.md (e o histórico dele no git log), o registo de prompts que existir em docs/, os commits com trailer Co-Authored-By (contagem por autor humano e por semana), as issues e os PRs (gh issue list / gh pr list, estado fechado), os testes e a cobertura por serviço que estão documentados;
- depois propõe o índice da parte 4 e, para cada secção, as fontes que vais usar. Não escrevas nada antes de eu aprovar.

Secções que espero (ajusta ao enunciado):
4.1 Ferramentas: que agentes foram usados e para quê; o modo de permissões (cada edição aprovada à mão, nunca modo automático) e as regras de leitura fora da pasta.
4.2 O CLAUDE.md: o que contém, como evoluiu (com commits) e porquê; as memórias/regras acrescentadas depois de incidentes.
4.3 Tarefas delegadas: tabela issue → o que o agente fez → o que o humano fez (plano revisto, aprovação, teste manual, PR, aprovação por outro membro). Usa issues reais do repositório.
4.4 C

[… 1818 caracteres omitidos (log ou texto colado) …]
````


## Sessão 34 — 01/12/2026 14:29 

### 34.1 — 01/12 14:29

````text
<pasted_content id="a47b">
Issue #74: Prometheus e Grafana em dev. Lê o CLAUDE.md e a issue.

PASSO 1, só leitura (não edites nada):
- vê o que já existe de métricas e observabilidade nos três serviços (observabilidade.py é uma cópia partilhada, verificada por scripts/verificar-copias.sh), no deploy/dev (compose, deploy.sh, nginx) e na pipeline;
- confirma as versões exatas das imagens que propões com docker manifest inspect;
- depois propõe um plano. Não edites nada antes de eu aprovar.

O que quero:
- Cada serviço expõe /metrics com: total de pedidos, erros (5xx e 4xx separados) e duração num histograma (para o p95), por serviço, método, rota e código. A etiqueta da rota é o MODELO da rota (por exemplo /bilhetes/{bilhete_id}), nunca o caminho real: sem IDs, códigos de bilhete, tokens nem query strings nas etiquetas. Pedidos a rotas inexistentes caem numa etiqueta única.
- O /metrics não passa pelo nginx público (nem em dev nem em prod); só o Prometheus o lê pela rede interna do compose.
- RabbitMQ: plugin rabbitmq_prometheus, com o número de mensagens por fila.
- Prometheus (versão exata) com a configuração e as regras em ficheiros no repositório; uma regra de alerta com significado (por exemplo, taxa de 5xx acima de um limite durante 5 minutos, ou uma fila a crescer durante 10 minutos). Explica no plano qual escolhes e porquê.
- Grafana (versão exata) com a fonte de dados e um painel em código (provisioning): pedidos/s, erros/s, p95 por serviço e tamanho das filas. Sem acesso anónimo; a password de admin vem do .env em dev (variável nova no .env.example, sem valor) e de um GitHub Secret no deploy. Eu crio o secret; dá-me só o nome.
- As portas do Prometheus e do Grafana ficam presas a 127.0.0.1 na VM; o acesso é por túnel SSH. Documenta o comando do túnel no deploy/dev/README.md.
- Na pipeline: promtool check config e check rules.
- Testes: /metrics existe; um pedido a /algo/123 fica registado com o modelo da rota e não com o 123; nenhuma etiqueta tem o valor de um cabeçalho Authorization ou de um código. Se mudares o observabilidade.py, muda-o nas três cópias e corre o verificar-copias.sh.
- Produção fica para a issue #76 (primeiro deploy completo); aqui é só dev, mas o desenho tem de servir para os dois.

Regras:
- Não leias nem edites o .env.
- Não corras docker compose no meu projeto de dev local. Verificações locais só com docker build --target teste, docker run --rm --label metro.testes=1, ou num projeto compose de teste com -p próprio e --env-file de um ficheiro falso, também no config. Nunca montes o socket do docker.
- Edita com Edit/Write. Commits pequenos e locais, em português, com #74. Sem push.
- No fim, faz um resumo: ficheiros, versões das imagens, a regra de alerta, os testes novos com as contagens antes e depois, e os passos que eu tenho de fazer (secret, túnel, verificar em dev).
</pasted_content id="a47b">
````

## Sessão 35 — 01/12/2026 15:24 

### 35.1 — 01/12 15:24

````text
<pasted_content id="8996">
Issue #75: testes de sistema em dev como job da pipeline. Segue o CLAUDE.md e as memórias.

Lê só: a issue, .github/workflows/servico.yml e os ci-cd-*.yml, deploy/dev/deploy.sh, deploy/dev/docker-compose.yml (portas e nginx da web), e a lista de rotas dos três serviços (grep por @app./@router.). Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
- Um job depois do deploy em dev, no runner da metro-dev, que testa o ambiente real pelos endereços locais da VM. Se falhar, a pipeline fica vermelha. Diz no plano se corre depois do deploy de cada serviço ou num workflow próprio, e porquê.
- Testes em pytest numa pasta própria (por exemplo tests-sistema/), a correr num docker run --rm com etiqueta metro.testes=sistema, sem o socket do docker e sem compose.
- Cobertura: health e version dos três serviços; fluxos públicos do Core (linhas, uma linha com paragens e horários, uma paragem, perturbações) e do Bilhetes (tipos de bilhete); a Web App responde e o /config.json está certo; os endpoints protegidos recusam sem token (401) e com um token inválido (401); o /metrics dá 404 na porta da API.
- Sem login nesta issue: não criar clientes nem mudar o realm do Keycloak. Os fluxos com login continuam nos testes manuais; escreve isso como limitação no README.
- Só leitura: os testes não criam, alteram nem apagam dados de dev.
- Tempo máximo por pedido e por job; tentativas curtas no arranque, para dar tempo ao deploy.

Poupança de contexto:
- Comandos de verificação em modo silencioso (pytest -q, docker build -q); se passarem, só as últimas linhas; se falharem, só as falhas.
- Lê só os ficheiros necessários e usa grep; não leias ficheiros grandes inteiros.
- Sem testes de mutação nem verificações extra, salvo se eu pedir.
- Quando eu aprovar o plano, grava-o em ~/planos/75.md (fora do repositório).
- Resumo final curto: commits, ficheiros, resultado dos testes (totais) e o que eu tenho de fazer.

Commits locais com #75, sem push.
</pasted_content id="8996">
````


## Sessão 36 — 01/12/2026 15:56 

### 36.1 — 01/12 15:56

````text
<pasted_content id="fb3b">
Issue #76, só a parte da migração do esquema (a produção fica para depois). Segue o CLAUDE.md e as memórias.

Lê só: a issue, deploy/dev/init-db/ e deploy/dev/init-db-bilhetes/ (todos os .sql), deploy/dev/deploy.sh, deploy/dev/docker-compose.yml (serviços *-db e montagens), deploy/prod/arrancar.sh e deploy/prod/promover.sh (só para o desenho servir os dois), e a secção de bases de dados do CLAUDE.md. Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
- Um mecanismo simples de migrações por serviço com base de dados (Core e Bilhetes): scripts SQL numerados, uma tabela de controlo com o que já foi aplicado (nome, checksum, data), cada script numa transação, e aplicação só dos que faltam.
- As bases que já existem (dev, com os scripts aplicados à mão; prod, só com os iniciais) têm de ser tratadas sem voltar a correr o que já lá está. Explica no plano como fazes esta linha de base, e se os scripts atuais são idempotentes.
- Corre no deploy.sh antes de subir a nova versão do serviço; se uma migração falhar, o deploy para e o serviço antigo continua a correr. Se o checksum de um script já aplicado mudar, falha com mensagem clara (scripts aplicados não se editam).
- Sem passwords nos argumentos nem nos logs: usa o padrão das memórias (docker compose exec -T <db> sh -c 'psql -U "$POSTGRES_USER" ...').
- Testes: num projeto compose de teste com -p próprio e --env-file falso (ou contentores --rm com a etiqueta metro.testes): base nova (aplica tudo), base com a linha de base (não reaplica), segunda execução (não faz nada), script com erro (para e não deixa meio aplicado), checksum alterado (recusa). Corre na pipeline.
- Documenta no deploy/dev/README.md como acrescentar uma migração. Para a produção, só o desenho no README (a aplicação fica para a parte da #76 que depende do DEI).

Poupança de contexto:
- Verificações em modo silencioso; se passarem, só as últimas linhas; se falharem, só as falhas.
- Lê só os ficheiros necessários e usa grep.
- Sem testes de mutação, salvo se eu pedir.
- Quando eu aprovar o plano, grava-o em .planos/76.md (pasta ignorada pelo git) e para aí.
- Resumo final curto: commits, ficheiros, testes (totais) e o que eu tenho de fazer.

Commits locais com "Refs #76" (não Closes), sem push.
</pasted_content id="fb3b">
````

## Sessão 37 — 02/12/2026 13:24 

### 37.1 — 02/12 13:24

````text
<pasted_content id="5053">
Issue #76, só a parte da migração do esquema (a produção fica para depois). Segue o CLAUDE.md e as memórias.

Lê só: a issue, deploy/dev/init-db/ e deploy/dev/init-db-bilhetes/ (todos os .sql), deploy/dev/deploy.sh, deploy/dev/docker-compose.yml (serviços *-db e montagens), deploy/prod/arrancar.sh e deploy/prod/promover.sh (só para o desenho servir os dois), e a secção de bases de dados do CLAUDE.md. Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
- Um mecanismo simples de migrações por serviço com base de dados (Core e Bilhetes): scripts SQL numerados, uma tabela de controlo com o que já foi aplicado (nome, checksum, data), cada script numa transação, e aplicação só dos que faltam.
- As bases que já existem (dev, com os scripts aplicados à mão; prod, só com os iniciais) têm de ser tratadas sem voltar a correr o que já lá está. Explica no plano como fazes esta linha de base, e se os scripts atuais são idempotentes.
- Corre no deploy.sh antes de subir a nova versão do serviço; se uma migração falhar, o deploy para e o serviço antigo continua a correr. Se o checksum de um script já aplicado mudar, falha com mensagem clara (scripts aplicados não se editam).
- Sem passwords nos argumentos nem nos logs: usa o padrão das memórias (docker compose exec -T <db> sh -c 'psql -U "$POSTGRES_USER" ...').
- Testes: num projeto compose de teste com -p próprio e --env-file falso (ou contentores --rm com a etiqueta metro.testes): base nova (aplica tudo), base com a linha de base (não reaplica), segunda execução (não faz nada), script com erro (para e não deixa meio aplicado), checksum alterado (recusa). Corre na pipeline.
- Documenta no deploy/dev/README.md como acrescentar uma migração. Para a produção, só o desenho no README (a aplicação fica para a parte da #76 que depende do DEI).

Poupança de contexto:
- Verificações em modo silencioso; se passarem, só as últimas linhas; se falharem, só as falhas.
- Lê só os ficheiros necessários e usa grep.
- Sem testes de mutação, salvo se eu pedir.
- Quando eu aprovar o plano, grava-o em .planos/76.md (pasta ignorada pelo git) e para aí.
- Resumo final curto: commits, ficheiros, testes (totais) e o que eu tenho de fazer.

Commits locais com "Refs #76" (não Closes), sem push.
</pasted_content id="5053">
````

## Sessão 38 — 02/12/2026 13:36 

### 38.1 — 02/12 13:36

````text
Executa o plano em .planos/76.md (issue #76, parte 1). Segue o CLAUDE.md e as memórias. Commits locais com "Refs #76", sem push. Resumo final curto, com o resultado dos 10 casos do testar.sh.
````

## Sessão 39 — 02/12/2026 17:11 

### 39.1 — 02/12 17:11

````text
<pasted_content id="e4bd">
Issue #77: blue-green e rollback (RNF-16), só a parte fora de produção. A ativação em produção fica para depois (o PR leva "Refs #77"). Segue o CLAUDE.md e as memórias.

Lê só: a issue, deploy/prod/ (docker-compose, nginx: metro.conf, destinos.conf, rotas.conf, proxy-comum.conf; arrancar.sh; promover.sh), os workflows promover-prod.yml e autorizar-prod.yml, e a secção "Migrações do esquema" do deploy/dev/README.md. Confirma o texto do RNF-16 com pdftotext -raw e mostra-me a linha. Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
- Duas cores (blue/green) para o Core, o Bilhetes, as Notificações e a Web App em produção. O nginx aponta para a cor ativa de cada serviço através de um ficheiro gerado; a troca é: subir a nova cor → health e version com o SHA certo pela rede interna → nginx -t → reload. A cor antiga só pára depois de um período curto sem erros.
- Rollback = voltar a apontar para a cor anterior, também com nginx -t, reload e verificação de que ficou ativa (isto fecha a falta de verificação do rollback no deploy.sh). Rollback automático se a verificação depois da troca falhar.
- As migrações (migrar.sh) correm antes de subir a nova cor; as duas cores partilham a base, por isso as migrações têm de ser compatíveis com a versão anterior (já está no README; reforça no plano).
- Os relays do outbox podem correr nas duas cores ao mesmo tempo durante a troca: confirma no código que o FOR UPDATE SKIP LOCKED e as confirmações do publisher tornam isso seguro, ou propõe outra coisa.
- Histórico de cada troca e de cada rollback no historico-promocoes.jsonl (ou no formato que já existe).
- Prova fora de produção: num projeto compose de teste com -p próprio, --env-file falso, portas só em 127.0.0.1 e etiqueta metro.testes, com o nginx de produção e o Core (base de teste): (a) troca com um ciclo de pedidos contínuos durante a troca, com 0 erros; (b) uma nova versão que falha o health → rollback automático e a cor antiga continua a servir; (c) rollback manual. Diz no plano se corre no portátil ou na metro-dev, e porquê.
- Não tocar em produção nem na metro-prod nesta issue.

Poupança de contexto:
- Verificações em modo silencioso; se passarem, só as últimas linhas; se falharem, só as falhas.
- Lê só os ficheiros necessários e usa grep.
- Sem testes de mutação, salvo se eu pedir.
- Quando eu aprovar o plano, grava-o em .planos/77.md e para aí.
- Resumo final curto: commits, ficheiros, resultado das provas e o que eu tenho de fazer.

Commits locais com "Refs #77", sem push.
</pasted_content id="e4bd">
````

## Sessão 40 — 02/12/2026 17:20 

### 40.1 — 02/12 17:20

````text
Executa o plano em .planos/77.md (issue #77, fora de produção). Segue o CLAUDE.md e as memórias. Commits locais com "Refs #77", sem push. Resumo final curto, com os totais de pedidos e erros de cada caso da prova.
````

## Sessão 41 — 02/12/2026 18:03 

### 41.1 — 02/12 18:03

````text
<pasted_content id="15d7">
Issue #82: relatório, partes 6 (CI/CD) e 7 (deploy e operação). Segue o CLAUDE.md, as memórias e o estilo do docs/relatorio/02-design.md e do 04-processo-ia.md (conclusão primeiro, cada facto com fonte).

Lê só: os ficheiros 06-* e 07-* em docs/relatorio/ (títulos e notas do enunciado), o docs/relatorio/README.md, o que o enunciado pede para estas partes (pdftotext -raw, só as linhas relevantes), .github/workflows/*.yml, deploy/dev/README.md, deploy/prod/README.md, deploy/prod/BLUEGREEN.md, tests-sistema/README.md, e gh pr view dos PRs #41 e #74 a #81 que sejam destes temas (só o corpo). Usa gh run list para números de execuções (contagens por workflow e resultado), sem abrir logs inteiros. Depois propõe o índice das duas partes com as fontes por secção. Não escrevas nada antes de eu aprovar.

Conteúdo esperado:
- Parte 6: estrutura da pipeline (servico.yml reutilizável e ci-cd-* por serviço), gates (lint, testes e cobertura ≥70%, verificar-copias, promtool, migrações, imagem por SHA, deploy em dev com smoke test e rollback, testes de sistema), concurrency, promoção para produção (promover-prod/autorizar-prod, histórico) e números reais das execuções.
- Parte 7: ambientes (dev e prod), configuração e segredos (RNF-10), migrações do esquema, observabilidade (Prometheus, Grafana, alerta), blue-green e rollback (RNF-16) com as provas do PR #81, cópias de segurança, e limitações atuais.
- Tudo o que depende da produção (IP fixo, HTTPS, ativação do blue-green, migrações em produção, primeiro deploy completo, observabilidade em produção) fica como [a completar pelo Diogo: <o quê>, depois da resposta do DEI].
- Sem IPs, sem nomes de máquinas pessoais, sem segredos.

Poupança de contexto:
- Lê só o necessário e usa grep; sem logs inteiros.
- Quando eu aprovar o índice, grava o plano em .planos/82.md e para aí.
- Resumo final curto: secções escritas, lista dos marcadores e fontes.

Commits locais com #82, sem push.
</pasted_content id="15d7">
````

## Sessão 42 — 02/12/2026 18:12 

### 42.1 — 02/12 18:12

````text
<pasted_content id="d56e">
Executa o plano em .planos/82.md (issue #82). Segue o CLAUDE.md e as memórias.

Linhas do historico-promocoes.jsonl da metro-prod, recolhidas a 02/12 (substitui a conta por "as três contas do grupo" / "um membro do grupo"):
{"data":"2026-11-29T11:25:52Z","quem":"<conta>","servico":"core","sha_anterior":"213bc0213c319aab5c03fec8b7b0f3137c6d82e4","sha_novo":"c275c374a9e5c951479d181feb796e52cb235333","resultado":"rollback","duracao_s":77}
{"data":"2026-11-29T11:28:26Z","quem":"<conta>","servico":"core","sha_anterior":"213bc0213c319aab5c03fec8b7b0f3137c6d82e4","sha_novo":"c275c374a9e5c951479d181feb796e52cb235333","resultado":"sucesso","duracao_s":10}
{"data":"2026-11-29T11:29:18Z","quem":"<conta>","servico":"core","sha_anterior":"c275c374a9e5c951479d181feb796e52cb235333","sha_novo":"213bc0213c319aab5c03fec8b7b0f3137c6d82e4","resultado":"sucesso","duracao_s":10}

Notas para as métricas DORA:
- O rollback das 11:25 foi provocado com --simular-falha na prova da #37; confirma com gh run view 46257175517 (só grep por "simul") e escreve-o assim. Não o contes como falha real de uma alteração.
- A promoção recusada no job verificar (run 46257505243) não está no histórico porque não tocou na produção; diz isso.
- São só 3 promoções, todas do Core e todas de provas: apresenta os números como prova do mecanismo, não como métricas de entrega reais, e deixa um marcador para o Diogo completar com as promoções da versão final.

Commits locais com #82, sem push. Resumo final curto, com a lista dos marcadores que sobram.
</pasted_content id="d56e">

 Podes ler os comentários do PR #41 (gh pr view 41 --comments, só as partes da prova na metro-prod) para a 6.4 e a 6.5.
Não mexas na parte 8 nesta issue: a remissão da 8.4 e da 8.7 para a 6.6 e a 7.6 fica anotada no resumo final, para eu fazer depois.
````

## Sessão 43 — 02/12/2026 18:34 

### 43.1 — 02/12 18:34

````text
<pasted_content id="3865">
Issues #76 e #77, parte de produção: ativação das migrações automáticas e do blue-green em produção, pela rede interna (o IP público, o DNS e o HTTPS ficam para depois do DEI). Segue o CLAUDE.md e as memórias. Tu não tocas na metro-prod: preparas o código e a prova; eu corro os workflows.

Lê só: deploy/prod/BLUEGREEN.md (passos da ativação), a secção "Migrações automáticas" do deploy/prod/README.md, deploy/prod/arrancar.sh, promover.sh, bluegreen.sh, docker-compose.yml, docker-compose.cores.yml, nginx/destinos*.conf, os workflows arranque-prod.yml, promover-prod.yml e autorizar-prod.yml, e deploy/dev/migrar.sh (só a interface). Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
- Arranque (arranque-prod.yml + arrancar.sh): sobe as bases, corre o migrar.sh para o Core e o Bilhetes (linha de base; em produção o Bilhetes 02 a 04 aplica-se de verdade), gera o ativas.conf (--gerar-inicial), sobe os serviços como <serviço>-blue com a sobreposição das cores e o destinos-bluegreen como destinos, e remove os contentores antigos sem cor só depois de as cores estarem saudáveis. Tira as montagens initdb.d do core-db e do bilhetes-db no compose de produção.
- Promoção (promover-prod.yml): passa a chamar o bluegreen.sh, com as migrações do SHA promovido, mantendo o autorizar-prod, a verificação do run verde do SHA, o concurrency producao, o --simular-falha e o histórico.
- Diz no plano o que acontece ao promover.sh, e como se volta atrás da ativação se algo correr mal (procedimento escrito, com as cópias de segurança já feitas).
- Prova antes de produção: estende o testes-bluegreen (ou um teste novo, no mesmo padrão: -p próprio, .env falso, etiqueta metro.testes, só 127.0.0.1, limpeza no trap) com o caso "ativação": parte de um estado como o de produção hoje (serviços sem cor e bases com o initdb), corre o arranque novo, e confirma: linha de base e Bilhetes 02-04 aplicados, cores blue ativas, 0 erros num tráfego contínuo durante a ativação (ou, se não for possível sem paragem, mede e diz quantos segundos), dados preservados.
- Segredos: se for preciso algum novo, diz só o nome; eu crio-o.

Poupança de contexto:
- Verificações em modo silencioso; lê só o necessário e usa grep.
- Sem testes de mutação.
- Quando eu aprovar o plano, grava-o em .planos/ativacao.md e para aí.
- Resumo final curto: commits, prova (totais), e a ordem exata dos passos que eu tenho de fazer em produção.

Commits locais com "Refs #76" e "Refs #77", sem push.
</pasted_content id="3865">
````

## Sessão 44 — 02/12/2026 18:41 

### 44.1 — 02/12 18:41

````text
Executa o plano em .planos/ativacao.md (issues #76 e #77, produção). Segue o CLAUDE.md e as memórias. Não toques na metro-prod. Commits locais com "Refs #76" e "Refs #77", sem push. Resumo final curto, com os totais de cada caso da prova (a até e) e a ordem exata dos passos em produção.
````

## Sessão 45 — 02/12/2026 22:58 

### 45.1 — 02/12 22:58

````text
<pasted_content id="ce94">
Relatório: preencher os marcadores de produção que já têm evidência (issues #76 e #77; sem plan mode, são só edições em docs/relatorio/06-cicd.md e 07-deploy-operacao.md). Segue o CLAUDE.md, as memórias e o estilo das partes 6 e 7.

Evidência (recolhida a 02/12; troca a conta por "um membro do grupo"):
- Ativação: run 46987008457 (Arranque da produção, sucesso), com os SHAs em produção (core, bilhetes e notificações 213bc02, web 00b1b04). Resultado na metro-prod: 4 serviços *-blue saudáveis, nenhum sem cor; cópia copias/antes-ativacao-20261202T223902Z (700); esquema_migracoes: core 01 e 02 linha de base e 03 APLICADA (o 03-linhas-ativas nunca tinha sido aplicado em produção: a linha de base por deteção apanhou-o); bilhetes 01 linha de base e 02, 03 e 04 aplicadas. O keycloak-db não foi recriado.
- Histórico (historico-promocoes.jsonl, linhas novas):
{"data":"2026-12-02T22:43:49Z","servico":"web","sha_anterior":"00b1b04…","sha_novo":"d477bf2…","resultado":"sucesso","duracao_s":51,"acao":"troca","cor_anterior":"blue","cor_nova":"green"}
{"data":"2026-12-02T22:45:16Z","servico":"notificacoes","sha_anterior":"213bc02…","sha_novo":"d477bf2…","resultado":"sucesso","duracao_s":47,"acao":"troca","cor_anterior":"blue","cor_nova":"green"}
{"data":"2026-12-02T22:46:51Z","servico":"bilhetes","sha_anterior":"213bc02…","sha_novo":"d477bf2…","resultado":"sucesso","duracao_s":47,"acao":"troca","cor_anterior":"blue","cor_nova":"green"}
{"data":"2026-12-02T22:49:12Z"

[… 2310 caracteres omitidos (log ou texto colado) …]
````

## Sessão 46 — 03/12/2026 10:33 

### 46.1 — 03/12 10:33

````text
<pasted_content id="418b">
Issue #86: RF-30 a RF-35, validação de bilhetes e evento BilheteValidado (serviço Bilhetes). Autor: Tomás. Segue o CLAUDE.md e as memórias.

Lê só: a issue #86 (gh issue view 86), services/bilhetes/app (bilhetes.py com calcular_estado, compra.py, repositorio.py, eventos.py, main.py, autenticacao.py; grep para o resto), deploy/dev/init-db-bilhetes/*.sql, docs/convencao-eventos.md, e as secções do Bilhetes, dos eventos e das migrações no CLAUDE.md. Confirma o texto de RF-30 a RF-35 com pdftotext -raw. Depois propõe um plano curto. Não edites nada antes de eu aprovar.

Decisões que quero no plano, com a tua recomendação e o porquê:
1. Quem pode chamar o endpoint de validação (um papel novo "validador" com uma conta de serviço no Keycloak, o papel staff, ou outra opção). Se mexer no realm: só com kcadm update ou partialImport SKIP, nunca OVERWRITE, e diz como chega à metro-dev e à produção.
2. Como o mesmo pedido repetido não cria um segundo registo (RF-33): um identificador do pedido enviado pelo validador, com restrição única.
3. Como evitar que duas validações em simultâneo do mesmo bilhete sejam as duas aceites (bloqueio da linha do bilhete), com teste de concorrência com tempos máximos de 15 s.
4. Se o Bilhetes confirma que a viagem e a paragem existem (chamada ao Core) ou as guarda tal como vêm; atenção ao RNF-01 (um serviço em baixo não pode parar os outros).
5. Regras de validade: usa as já existentes (calcular_estado e os pressupostos do CLAUDE.md); a primeira validação de um passe ativa o período (primeira_validacao_em), e um bilhete de viagens consome uma.
6. Formato do BilheteValidado: identificador único da validação, viagem, paragem, instante e tipo de bilhete; sem código do bilhete nem sub; routing key no padrão dos outros eventos; documentado no docs/convencao-eventos.md.
7. Consulta da atividade (RF-35) só para o staff, com filtros por bilhete, linha, viagem e período, e paginação. Se a linha não estiver na validação, diz como se filtra por ela.

Regras:
- Alterações ao esquema num script novo (05-…) do migrar.sh, compatível com a versão anterior (só acrescentar).
- O código do bilhete nunca aparece em logs, métricas nem respostas da atividade.
- Testes unitários e de integração (PostgreSQL real), com os nomes a começar pelo ID do requisito.

Poupança de contexto:
- Verificações em modo silencioso; lê só o necessário e usa grep.
- Sem testes de mutação.
- Quando eu aprovar o plano, grava-o em .planos/86.md e para aí.
- Resumo final curto.

Commits locais com #86, sem push.
</pasted_content id="418b">
````

## Sessão 47 — 03/12/2026 10:40 

### 47.1 — 03/12 10:40

````text
Executa o plano em .planos/86.md (issue #86). Segue o CLAUDE.md e as memórias. Commits locais com #86, sem push. Resumo final curto: commits, testes (totais antes e depois por serviço), o que mudou no autenticacao.py, a confirmação de que o criar-validador.sh não mostra o segredo, e o que eu tenho de fazer (realm na metro-dev e no portátil).
````

## Sessão 48 — 03/12/2026 11:57 
### 48.1 — 03/12 11:57

````text
<pasted_content id="b01c">
Issue #91: RF-15 a RF-18, gestão da rede e dos horários pelo staff, com o evento HorárioAlterado (serviço Core). Autor: Bernardo. Segue o CLAUDE.md e as memórias.

Lê só: a issue #91 (gh issue view 91), services/core/app (main.py, repositorio.py, perturbacoes.py, eventos.py, autenticacao.py; grep para o resto), deploy/dev/init-db/*.sql, docs/convencao-eventos.md e as secções do Core, dos eventos e das migrações no CLAUDE.md. Confirma o texto de RF-15 a RF-18 com pdftotext -raw. Depois propõe um plano curto. Não edites nada antes de eu aprovar.

Decisões que quero no plano, com a tua recomendação e o porquê:
1. Desativar uma paragem (RF-15): o que acontece às linhas e viagens que passam por ela (recusar enquanto estiver numa linha ativa, ou permitir e escondê-la), e como as consultas públicas e as perturbações se comportam.
2. Sequência das paragens de uma linha (RF-16): substituída de forma atómica, validada (sem repetições nem buracos) e coerente com as viagens que já existem.
3. Horários (RF-17): tipos de dia, viagens e horas por paragem. Nunca apagar viagens que possam já estar referidas noutros serviços (validações e lotação usam o viagem_id): desativar em vez de apagar.
4. "Alteração publicada" (RF-18): cada escrita é publicada logo, ou há um passo explícito de publicação. Diz qual e porquê.
5. Eventos: o HorárioAlterado (e um da rede, se o separares), com dados mínimos (IDs e o que mudou), routing keys no padrão core.*, pelo outbox, documentados no docs/convencao-eventos.md. As Notificações (#96) vão consumi-los.
6. Quem gera os IDs (o staff ou o servidor), no formato dos que já existem.
7. Escritas concorrentes de dois membros do staff sobre o mesmo recurso (por exemplo, uma versão com 409 em conflito), ou porque não é preciso.

Regras:
- Só o staff escreve; as consultas públicas continuam como estão.
- Alterações ao esquema num script novo do Core (04-…) do migrar.sh, compatível com a versão anterior (só acrescentar).
- Testes unitários e de integração (PostgreSQL real), com os nomes a começar pelo ID do requisito.
- A capacidade das viagens (RF-40) fica para a #93, não entra aqui.
- Divide o plano em duas partes que se possam executar em sessões separadas: parte A (RF-15 e RF-16: paragens, linhas e sequência) e parte B (RF-17 e RF-18: horários e evento), cada uma com os seus commits e testes a passar no fim.

Poupança de contexto:
- Verificações em modo silencioso; lê só o necessário e usa grep.
- Sem testes de mutação.
- Sem provas extra fora do pedido; se achares uma necessária, pergunta-me primeiro.
- Quando eu aprovar o plano, grava-o em .planos/91.md e para aí.
- Resumo final curto.

Commits locais com #91, sem push.
</pasted_content id="b01c">
````

## Sessão 49 — 03/12/2026 12:02 

### 49.1 — 03/12 12:02

````text
Executao o plano em .planos/91.md (issue #91: RF-15 e RF-16). Segue o CLAUDE.md e as memórias. 
````

## Sessão 50 — 03/12/2026 14:08 

### 50.1 — 03/12 14:08

````text
<pasted_content id="0070">
Issue #92 (Bernardo): Notificações, RF-52 a RF-54, subscrições e preferências. Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Endpoints só com o papel passageiro; a identidade vem sempre do sub do token:
   - POST /subscricoes {tipo: "linha"|"paragem"|"viagem", alvo_id}: 201 se nova; se já existir a mesma (sub, tipo, alvo_id), devolve a existente com 200, sem duplicar.
   - GET /subscricoes: só as do próprio.
   - DELETE /subscricoes/{id}: 204; 404 se não existir ou for de outro passageiro (nunca revelar que existe).
   - Máximo de 100 subscrições por passageiro (422 acima).
2. O alvo_id não é confirmado no Core (RNF-01): só se valida o formato, igual ao do Core (linhas e paragens [A-Za-z0-9_-]{1,10}, viagens {1,20}).
3. Preferências: GET /preferencias e PUT /preferencias {canais: [...], tipos_evento: [...]}. Canais válidos: "app" e "email". Tipos de evento válidos: "perturbacao", "horario", "rede". Por omissão (sem registo): canais ["app"] e todos os tipos. Listas vazias ou valores desconhecidos dão 422.
4. Subscrições com uma coluna ativa (por omissão TRUE), para a #96 as poder marcar como inativas quando a linha ou paragem for desativada (A-15). Aqui não se usa.
5. Migrações: o serviço de Notificações passa a usar o migrar.sh, como o Core e o Bilhetes:
   - migrar.sh: acrescenta "notificacoes" ao mapa (notificacoes-db, init-db-notificacoes/), com a linha de base do 01 detetada pela tabela que ele cria;
   - script novo 02-subscricoes.sql (só acrescenta);
   - dev: deploy.sh corre a migração também para as notificações, e o docker-compose de dev deixa de montar o initdb no notificacoes-db;
   - produção: o mesmo no docker-compose de produção, no arrancar.sh e no promover-prod.yml (com o preparar-migracoes, como no core e no bilhetes);
   - testes das migrações: acrescenta as notificações ao testar.sh (base nova e linha de base).

Poupança (obrigatório):
- Lê só: a issue (gh issue view 92), services/notificacoes/app, deploy/dev/migrar.sh, deploy/dev/deploy.sh, deploy/dev/init-db-notificacoes, os dois docker-compose, deploy/prod/arrancar.sh, .github/workflows/promover-prod.yml e o testar.sh das migrações; grep para o resto.
- No portátil, só ruff e testes unitários (pytest -q, só as falhas). Não corras testes de integração, Docker nem scripts de migração: o CI corre-os. Escreve os testes de integração e os casos do testar.sh na mesma, sem os correr.
- Testes essenciais: um por regra de negócio e por caso de segurança (401, 403, ver e apagar a subscrição de outro); cobertura ≥70%. Nomes a começar pelo ID do requisito.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #92, sem push.
</pasted_content id="0070">
````


## Sessão 51 — 03/12/2026 15:14 

### 51.1 — 03/12 15:14

````text
<pasted_content id="fc95">
Issue #93 (Bernardo): RF-40 a RF-42 e RF-44, lotação no Core a partir do BilheteValidado. Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Capacidade (RF-40): a coluna capacidade das viagens já existe (valor por omissão). O staff define-a no POST /viagens e no PATCH /viagens/{id} (inteiro de 1 a 2000; 422 fora disso). O PATCH só com a capacidade gera o HorarioAlterado com campos ["capacidade"].
2. Ocupação (RF-41): tabela ocupacao_viagens (viagem_id, data_servico, ocupacao, PRIMARY KEY (viagem_id, data_servico)) e tabela eventos_processados (id_evento PRIMARY KEY, recebido_em). Script novo do Core (05-…) do migrar.sh, só acrescenta.
3. Consumidor no Core: uma thread arrancada no lifespan (como o relay), com o pika: fila durável "core.lotacao" ligada à routing key bilhetes.bilhete.validado no exchange que a convenção já usa, prefetch 10, ack manual só DEPOIS do commit na base, e reconexão com backoff exponencial. Mensagem malformada ou de versão desconhecida: regista um aviso (sem dados pessoais) e faz ack (não fica em ciclo).
4. Duplicados (RF-44): numa só transação, INSERT INTO eventos_processados (id_evento) ON CONFLICT DO NOTHING; só se a linha for nova é que se faz o upsert da ocupação (+1). Um evento repetido não muda nada. Uma viagem desconhecida no Core é ignorada (regista aviso), mas o evento conta como processado.
5. Consulta (RF-42): GET /viagens/{id}/ocupacao?data=AAAA-MM-DD, só para o staff, com capacidade, ocupacao, disponivel (nunca negativo) e percentagem. Sem data, usa a data de serviço de hoje (regra do A-17). 404 para uma viagem inexistente.
6. RF-43 (nível para o passageiro) fica fora do âmbito.
7. Documenta o consumidor e a fila no docs/convencao-eventos.md e no CLAUDE.md.

Poupança (obrigatório):
- Lê só: a issue (gh issue view 93), services/core/app (main.py, repositorio.py, relay.py, eventos.py; grep para o resto), docs/convencao-eventos.md, deploy/dev/init-db/ e a secção do RabbitMQ e dos eventos no CLAUDE.md.
- No portátil, só ruff e testes unitários (pytest -q, só as falhas). Não corras testes de integração, Docker nem scripts de migração: o CI corre-os. Escreve na mesma os testes de integração (consumo com o RabbitMQ real, evento repetido não conta duas vezes, ack só depois do commit) e acrescenta o script novo ao testar.sh das migrações, sem os correr.
- Testes essenciais: um por regra de negócio e por caso de segurança (401/403 na consulta); cobertura ≥70%. Nomes a começar pelo ID do requisito.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #93, sem push.
</pasted_content id="fc95">
````


## Sessão 52 — 03/12/2026 16:05 

### 52.1 — 03/12 16:05

````text
<pasted_content id="695e">
O CI do Core falhou em 3 testes de integração que ficaram desatualizados com a #93:
1. tests/integracao/test_integracao_esquema.py:65 (test_rnf18_scripts_criam_as_tabelas_numa_base_vazia): a lista de tabelas esperada não tem ocupacao_viagens nem eventos_processados.
2. tests/integracao/test_integracao_rf17_rf18.py:131 (test_rf17_criar_viagem_igual_nos_dois_modos) e :184 (test_rf17_alterar_e_desativar_viagem_iguais_nos_dois_modos): o valor esperado da viagem não tem o campo capacidade, que as respostas passaram a trazer (o obtido tem capacidade 80).
Atualiza os valores esperados destes 3 testes (sem os enfraquecer: as tabelas e os campos continuam a ser comparados por inteiro). Procura com grep outros testes de integração que comparem a viagem ou a lista de tabelas por inteiro, e atualiza-os também. Não corras os testes de integração. Commit local com #93 e resumo em 3 linhas.
</pasted_content id="695e">
````

## Sessão 53 — 03/12/2026 16:15 

### 53.1 — 03/12 16:15

````text
<pasted_content id="2519">
Issue #96 (Bernardo): Notificações, RF-60 a RF-62, envio a partir dos eventos do Core. Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Consumidor no serviço de Notificações, como o da lotação no Core: thread no lifespan com o pika, fila durável "notificacoes.eventos" ligada a core.perturbacao.alterada, core.horario.alterado e core.rede.alterada; prefetch 10; ack só depois do commit; reconexão com backoff. Mensagem malformada ou de versão desconhecida: aviso sem dados pessoais e ack.
2. Passageiros afetados (RF-60), só com subscrições ativas:
   - perturbação numa linha: quem subscreve a linha ou uma viagem dessa linha;
   - perturbação numa paragem: quem subscreve a paragem, e quem subscreve uma linha que passa nela (subscrição indireta, como diz o RF-60). As linhas que servem a paragem obtêm-se do Core (GET /paragens/{id}), com timeout de 5 s; se o Core não responder, não faz ack (a mensagem volta e tenta-se mais tarde);
   - horário: quem subscreve a viagem_id ou a linha_id do evento;
   - rede: quem subscreve a linha ou a paragem; se a ação for desativar (linha_desativada ou paragem_desativada), essas subscrições passam a inativas (A-15), depois de notificadas.
3. Preferências (RF-61): só os tipos de evento que o passageiro escolheu (perturbacao, horario, rede) e só pelos canais escolhidos. Sem preferências guardadas, usa os valores por omissão da #92.
4. Canais: "app" grava a notificação numa caixa de entrada (tabela notificacoes) e o 

[… 1813 caracteres omitidos (log ou texto colado) …]
````

## Sessão 54 — 03/12/2026 16:53 
### 54.1 — 03/12 16:53

````text
O CI das Notificações deu 5 ERROR nos testes de integração com o RabbitMQ, todos com "Falta TESTES_RABBITMQ_URL: estes testes precisam do RabbitMQ". Compara o .github/workflows/ci-cd-notificacoes.yml com o ci-cd-core.yml (e o servico.yml) e passa às Notificações o mesmo input do RabbitMQ de testes (imagem_rabbitmq_testes, com a mesma etiqueta exata), para o TESTES_RABBITMQ_URL ser definido como no Core. Não mudes os testes nem os saltes. Commit local com #96 e resumo em 2 linhas.
````

## Sessão 55 — 03/12/2026 16:57 

### 55.1 — 03/12 16:57

````text
<pasted_content id="eb01">
O teste test_rf60_fila_duravel_ligada_so_aos_tres_eventos_do_core falha no CI: depois de publicar, espera 3 mensagens na fila e encontra 1 ("assert broker.mensagens() == 3 / E assert 1 == 3").
Descobre qual é a causa:
1. Se a fila notificacoes.eventos não está ligada às três routing keys (core.perturbacao.alterada, core.horario.alterado, core.rede.alterada), ou alguma está escrita de forma diferente da que o Core publica, corrige o código. Isto é o mais importante: sem isso, o consumidor perde eventos.
2. Se as ligações estão certas e é o teste que conta cedo demais, publica com confirmações (confirm_delivery) ou espera, com um tempo máximo, até a contagem estabilizar.
Não enfraqueças o teste. Diz-me qual das duas era a causa. Commit local com #96 e resumo em 3 linhas.
</pasted_content id="eb01">
````

## Sessão 56 — 03/12/2026 17:01

### 56.1 — 03/12 17:01

````text
<pasted_content id="6cf1">
Issue #87 (Tomás): RF-36, simulador de validador. Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Um módulo de linha de comandos no Bilhetes (services/bilhetes/simulador/, executado com python -m simulador), com testes em services/bilhetes/tests para o CI os correr. Sem dependências novas além das que o Bilhetes já tem.
2. Autenticação como um validador real: token com grant_type=client_credentials no cliente validador. O segredo vem só da variável de ambiente VALIDADOR_CLIENT_SECRET (nunca de argumentos nem de ficheiros do repositório) e nunca aparece na saída nem nos logs. Sem o segredo, termina com uma mensagem clara.
3. Usa só o POST /validacoes, com um Idempotency-Key novo por pedido (o mesmo em cada repetição de um pedido que falhou por rede).
4. Viagens: lê do Core público (GET /linhas e GET /linhas/{id}/horario) as viagens de hoje e escolhe ao acaso, com a linha, a data de serviço e uma paragem da viagem. O instante é o atual.
5. Bilhetes: lê os códigos de um ficheiro dado por --codigos (um por linha, ficheiro local fora do repositório; acrescenta "*.codigos" ao .gitignore). Com --recusadas P (percentagem), gera também códigos inexistentes para mostrar recusas.
6. Opções: --url-bilhetes, --url-core, --url-keycloak, --ritmo (pedidos por segundo, máximo 20), --duracao (segundos), --semente (para repetir). Recusa URLs que não sejam localhost ou um IP privado, salvo com --permitir-producao.
7. Saída: uma linha por pedido (resultado, motivo, viagem) SEM o código do bilhete; no fim, um resumo (aceites, recusadas por motivo, erros).
8. Documenta no README do Bilhetes como correr o simulador em dev, incluindo como pôr o segredo na variável sem o mostrar (ler na metro-dev com o kcadm e passar diretamente para a variável).

Poupança (obrigatório):
- Lê só: a issue (gh issue view 87), services/bilhetes/app/validacao.py e main.py (só a parte do POST /validacoes), deploy/dev/keycloak/README.md (secção do cliente validador); grep para o resto.
- No portátil, só ruff e testes unitários (pytest -q, só as falhas), com o HTTP simulado nos testes. Não corras Docker nem o simulador contra nenhum ambiente.
- Testes essenciais: pedidos com chave nova, repetição com a mesma chave, ritmo máximo, recusa de URLs públicas, o segredo e os códigos nunca na saída; cobertura ≥70%. Nomes a começar por test_rf36.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #87, sem push.
</pasted_content id="6cf1">
````

## Sessão 57 — 03/12/2026 17:22

### 57.1 — 03/12 17:22

````text
<pasted_content id="1c4c">
Issue #88 (Tomás): Web App, atividade de validação para o staff (RF-35). Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Página /gestao/validacoes, com RotaProtegida papel=staff, e uma entrada "Atividade de validação" no grupo Gestão do src/navegacao.js (o grupo passa a aparecer ao staff).
2. Usa o GET /api/bilhetes/validacoes através do api/cliente.js (com o token), com os filtros bilhete_id, linha_id, viagem_id, desde e ate. Os campos de data são datetime-local, convertidos para ISO com o offset de Lisboa; "ate" é exclusivo, e isso está escrito junto ao campo.
3. Os filtros ficam no URL (query string), para a página poder ser partilhada e recarregada; o botão "Procurar" aplica-os.
4. Resultados: data e hora em Lisboa, linha, viagem, data de serviço, paragem, tipo de bilhete e bilhete_id. Em ecrã largo, uma tabela; a 360 px, cartões. Nunca mostra o código do bilhete (a API nem o devolve).
5. Paginação com "Anterior" e "Seguinte", com o pagina e o tem_seguinte da API; limite 50.
6. Estados: a carregar, lista vazia ("Sem validações para estes filtros"), erro 401/403 (sessão), 422 (filtros inválidos, com a mensagem) e erro de rede, com "Tentar de novo".
7. Tema e cartões da #70; sem deslocamento horizontal a 360 px; texto livre sempre como texto.

Poupança (obrigatório):
- Lê só: a issue (gh issue view 88), services/web/src/navegacao.js, src/rotas.jsx, src/api/cliente.js, uma página existente com filtros ou lista (por exemplo src/paginas/MeusBilhetes.jsx) como modelo, e o README da Web; grep para o resto.
- No portátil, só npm run lint e os testes (npm test), com o resultado curto. Não corras o npm run dev nem o Docker.
- Atualiza os testes da navegação que digam que o grupo Gestão nunca aparece.
- Testes essenciais: staff vê a página e o passageiro não; os filtros vão para o pedido e para o URL; a paginação; os estados vazio e de erro; o código do bilhete nunca aparece. Cobertura ≥70%.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #88, sem push.
</pasted_content id="1c4c">
````

## Sessão 58 — 04/12/2026 12:01 

### 58.1 — 04/12 12:01

````text
<pasted_content id="8b0e">
Issue #94 (Bernardo), sessão 1 de 2: Web App, subscrições, preferências, caixa de notificações e lotação. Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Acesso às Notificações pela mesma origem: /api/notificacoes/ no proxy do Vite, no nginx do contentor web e, se faltar, no nginx de produção (confirma no rotas.conf), como já está para o /api/core e o /api/bilhetes.
2. Página /subscricoes (passageiro): lista as minhas subscrições (tipo, alvo e ligação para a linha, paragem ou viagem); botão "Remover"; um formulário para subscrever uma linha, uma paragem ou uma viagem (com o ID). Juntar também um botão "Subscrever" nas páginas da linha, da paragem e da viagem que já existem, visível só ao passageiro, que mostra "Subscrita" quando já existe.
3. Preferências (na mesma página, numa secção): os canais (app, email) e os tipos de evento (perturbacao, horario, rede) como caixas de seleção, com os valores por omissão da API; "Guardar", com mensagem de sucesso ou erro. Pelo menos um canal e um tipo (validado antes de enviar).
4. Página /notificacoes (passageiro): as minhas notificações, mais recentes primeiro, com "Mais antigas" para a paginação; o texto sempre como texto.
5. Lotação (staff): na página da viagem, uma secção "Ocupação" com a capacidade, a ocupação, o disponível e uma barra com a percentagem (com texto, não só cor), e um campo de data (por omissão, hoje).
6. Menu (navegacao.js): "As minhas subscrições" e "Notificações" para o passageiro, no grupo Bilhetes ou num grupo "A minha conta"; a lotação não tem entrada (está na página da viagem).
7. Tema e cartões da #70; sem deslocamento horizontal a 360 px; estados de carregamento, vazio e erro como nas outras páginas.

Poupança (obrigatório):
- Lê só: a issue (gh issue view 94), services/web/src/navegacao.js, rotas.jsx, api/cliente.js, as páginas da linha, da paragem e da viagem, a página de atividade de validação (modelo de lista com filtros), vite.config, o nginx do contentor web e o deploy/prod/nginx/rotas.conf; grep para o resto.
- No portátil, só npm run lint e os testes (npm test), com o resultado curto. Não corras o npm run dev nem o Docker.
- Testes essenciais: cada página só para o papel certo; subscrever, remover e guardar as preferências enviam o pedido certo; o botão "Subscrever" não aparece a visitantes nem ao staff; a lotação só aparece ao staff. Cobertura ≥70%.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #94, sem push.
</pasted_content id="8b0e">
````

## Sessão 59 — 04/12/2026 12:10 (

### 59.1 — 04/12 12:10

````text
<pasted_content id="7216">
Issue #94 (Bernardo), sessão 2 de 2: Web App, gestão da rede e dos horários pelo staff (RF-15 a RF-17). A sessão 1 já está no ramo (git log main..HEAD). Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Página /gestao/rede (RotaProtegida papel=staff), com a entrada "Gestão da rede" no grupo Gestão do menu, e quatro secções (cartões): Paragens, Linhas, Tipos de dia e calendário, Viagens.
2. Paragens: lista (com o estado ativa/inativa, com texto); criar (id e nome); alterar o nome; desativar.
3. Linhas: lista; criar (id, nome e a sequência das paragens ativas, escolhidas por ordem, com botões para subir e descer); alterar o nome; substituir a sequência (só se a API deixar: mostra a mensagem do 409 quando a linha tem viagens, a dizer que um percurso novo é uma linha nova); desativar.
4. Tipos de dia: lista, criar e alterar o nome. Exceções do calendário: um formulário com a data, o tipo de dia e a descrição (PUT, cria ou substitui).
5. Viagens: escolher a linha e ver as suas viagens; criar (id, tipo de dia, capacidade e uma hora HH:MM por paragem da sequência, por ordem; aceita horas até 47:59); alterar as horas, o tipo de dia e a capacidade; desativar.
6. Desativar é irreversível: pede confirmação na própria página (um segundo botão "Confirmar desativação"), nunca com window.confirm.
7. Os erros da API (409, 422) aparecem junto do formulário, com a mensagem da API como texto. Depois de cada escrita, a lista correspondente é recarregada.
8. Tema e cartões da #70; a 360 px sem deslocamento horizontal (as listas passam a cartões).

Poupança (obrigatório):
- Lê só: as rotas de escrita do Core (grep por @app.post, @app.patch e @app.put em services/core/app/main.py e os corpos em app/rede.py), services/web/src/navegacao.js, rotas.jsx, api/cliente.js, e a página /subscricoes da sessão 1 como modelo; grep para o resto.
- No portátil, só npm run lint e os testes (npm test), com o resultado curto. Não corras o npm run dev nem o Docker.
- Testes essenciais: só o staff vê a página; criar, alterar e desativar enviam o pedido certo; a confirmação da desativação; os erros 409 e 422 aparecem; as horas da viagem pela ordem da sequência. Cobertura ≥70%.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, o que eu tenho de fazer.
Commits locais com #94, sem push.
</pasted_content id="7216">
````

## Sessão 60 — 04/12/2026 14:30

### 60.1 — 04/12 14:30

````text
Teste manual da #94: as páginas /subscricoes e /notificacoes abrem bem pelo endereço, mas no Menu, ao carregar em "As minhas subscrições", o endereço não muda e não navega (sem erro visível). Vê a entrada no src/navegacao.js e como o MenuLateral a mostra (caminho, NavLink e o fecho do menu ao clicar), compara com uma entrada que funciona (por exemplo "Os meus bilhetes"), e corrige; confirma também a entrada "Notificações". Junta um teste que clica na entrada do menu e verifica que a rota muda.
Aproveita para alinhar ao topo as duas caixas das preferências (Canais e Tipos de evento), que estão desalinhadas.
Só npm run lint e npm test. Commit local com #94, resumo em 3 linhas.
````


## Sessão 61 — 04/12/2026 15:01 

### 61.1 — 04/12 15:01

````text
<pasted_content id="4b6c">
Issue #89 (Bernardo): testes ponta a ponta com Playwright a 360 px (RNF-19). Segue o CLAUDE.md e as memórias.

Decisões já tomadas:
1. Playwright em services/web (@playwright/test com versão exata; o lockfile gerado num contentor com a mesma imagem do Dockerfile), testes em services/web/e2e/, com dois projetos: "telemovel" (360x640) e "computador" (1280x800).
2. Verificação comum em todas as páginas: sem deslocamento horizontal (document.documentElement.scrollWidth <= window.innerWidth), o título h1 visível, e o menu abre e fecha (o botão e o Esc).
3. Conjunto "publico" (sem login): início, linhas, uma linha (paragens e horários), uma paragem, uma viagem, perturbações, tipos de bilhete. Corre no CI como um job novo no servico.yml, só no serviço web, depois do deploy em dev (como os testes de sistema): docker run --rm com a imagem oficial do Playwright (etiqueta exata confirmada com docker manifest inspect), --network host, a etiqueta metro.testes=e2e, sem o socket do docker, contra a Web App da metro-dev pelo localhost da VM.
4. Conjunto "sessao" (com login): passageiro (comprar um bilhete Simples, os meus bilhetes e o detalhe com o QR, subscrever e remover, preferências, notificações) e staff (atividade de validação, gestão da rede: só abrir e criar uma paragem de teste com um ID aleatório, ocupação numa viagem). Corre só no portátil, contra o npm run dev e o Keycloak local; as credenciais dos utilizadores de teste vêm de variáveis de ambiente (E2E_PASSAGEIRO_USER, E2E_PASSAGEIRO_PASSWORD, E2E_STAFF_USER, E2E_STAFF_PASSWORD), nunca do repositório, e não aparecem nos relatórios (sem trace nem vídeo nos passos de login).
5. Documenta no README da Web: como correr os dois conjuntos, as variáveis, e porque é que o "sessao" não corre no CI (o login exige HTTPS ou localhost).

Poupança (obrigatório):
- Lê só: a issue (gh issue view 89), services/web/package.json, src/rotas.jsx, src/navegacao.js, o servico.yml (o job dos testes de sistema como modelo) e o README da Web; grep para o resto.
- No portátil, só npm run lint, npm test e npx playwright test --list (para confirmar que os testes são encontrados). Não corras os testes Playwright contra nenhum ambiente: o conjunto "publico" corre no CI depois do merge, e o "sessao" corro eu.
- Sem provas extra nem testes de mutação.
- Resumo final em 5 linhas: commits, totais de testes, os comandos que eu tenho de correr.
Commits locais com #89, sem push.
</pasted_content id="4b6c">
````

## Sessão 62 — 04/12/2026 15:45 

### 62.1 — 04/12 15:45

````text
<pasted_content id="f281">
Issue #106: HTTPS em produção com uma autoridade própria (mkcert), pela rede interna, porque o DEI não respondeu. Segue o CLAUDE.md e as memórias. Tu não tocas na metro-prod nem nos ficheiros do certificado: preparas o código, a prova e os passos; eu corro-os.

Lê só: a issue, deploy/prod/ (docker-compose.yml, docker-compose.cores.yml, nginx/*, arrancar.sh, bluegreen.sh, README.md, BLUEGREEN.md), .github/workflows/arranque-prod.yml, deploy/dev/keycloak/realm-metroisjustabus.json (só os clientes e os redirect URIs), e a parte do Keycloak e do issuer nos autenticacao.py (só um, são cópias). Depois propõe um plano curto. Não edites nada antes de eu aprovar.

O que quero:
1. nginx de produção: HTTPS na 443 (TLS 1.2 e 1.3), com o certificado e a chave numa pasta da VM fora do repositório (por exemplo ~/metroisjustabus-prod/certs), montada só de leitura e verificada pelo arrancar.sh (o arranque recusa, com uma mensagem clara, se faltarem). A 80 redireciona para a 443. Cabeçalhos HSTS só curtos (por causa da autoridade própria). O blue-green, os upstreams e as rotas não mudam.
2. Keycloak: o endereço público passa a https://<IP>/auth (o url_publico do arranque), com o proxy do nginx em HTTPS (cabeçalhos X-Forwarded-Proto). Os redirect URIs e as web origins do cliente web passam a HTTPS, aplicados com kcadm update (nunca partialImport OVERWRITE), num script idempotente documentado. O default do url_publico no arranque-prod.yml passa ao IP atual em HTTPS.
3. Serviços: o issuer esperado (KEYCLOAK_ISSUER) passa ao HTTPS público; o JWKS continua pelo endereço interno. Confirma que o autenticacao.py não precisa de mudar.
4. Web: o /config.json continua com /auth; confirma que o check-sso silencioso funciona em HTTPS.
5. Prova: estende o testar-ativacao.sh (ou uma prova nova no mesmo padrão: -p próprio, .env falso, etiqueta metro.testes, só 127.0.0.1) com um certificado gerado no momento só para a prova: 443 responde, 80 redireciona, a falta do certificado faz o arranque recusar.
6. Documentação: como gerar o certificado com o mkcert (no portátil do Diogo, a chave da autoridade nunca sai de lá), como o copiar para a VM (scp, permissões 600), como renová-lo se o IP mudar, como cada membro instala só o rootCA.pem (e como o remove no fim do semestre), e a limitação (só nos computadores com a autoridade instalada).

Poupança:
- Lê só o necessário e usa grep.
- Sem testes de mutação nem provas extra fora do pedido.
- Quando eu aprovar o plano, grava-o em .planos/106.md e para aí.

Commits locais com #106, sem push.
</pasted_content id="f281">
````

## Sessão 63 — 04/12/2026 15:56 

### 63.1 — 04/12 15:56

````text
<pasted_content id="c030">
> Executa o plano em .planos/106.md (issue #106). Segue o CLAUDE.md e as
  memórias. Podes confirmar num contentor descartável (docker run --rm com a
  etiqueta metro.testes) que a imagem nginx-unprivileged arranca com outro UID
  e o grupo 0, como diz a decisão 1. Não corras as provas (testar-ativacao.sh
  e testar.sh): eu corro-as. Só bash -n e shellcheck num contentor nos
  scripts. Commits locais com #106, sem push. Resumo final em 5 linhas, com a
  ordem exata dos passos que eu tenho de fazer na metro-prod.
</pasted_content id="c030">
````

## Sessão 64 — 04/12/2026 16:21 
### 64.1 — 04/12 16:21

````text
<pasted_content id="593b">
O testar-ativacao.sh deu 2/6 no portátil (o testar.sh deu 4/4). Linhas do erro:
    Ativação do blue-green e das migrações: o .../prod-d/nginx/destinos.conf ainda não usa as cores.
    error while interpolating services.nginx.user: required variable NGINX_USER is missing a value
    ::error::Não foi possível ler as montagens dos contentores. Nada foi feito.
Há um docker compose com o compose novo a correr antes de o NGINX_USER estar no .env (provavelmente a leitura das montagens na ativação, que ainda devia usar o compose antigo, ou o .env antigo/falso sem a variável). Corrige no arrancar.sh (e no .env falso da prova, se for preciso) para que a variável esteja definida antes de qualquer comando compose com o ficheiro novo, sem tirar o ":?" (a falta tem de continuar a dar erro claro). Vê se o bluegreen.sh tem o mesmo problema. Não corras as provas; eu corro-as. Commit local com #106 e resumo em 3 linhas.
</pasted_content id="593b">
````


## Sessão 65 — 05/12/2026 11:04 

### 65.1 — 05/12 11:04

````text
<pasted_content id="9bee">
O job "Testes ponta a ponta em dev" (servico.yml, #89) falha na metro-dev no tar que copia os testes para o contentor do Playwright:
  tar: ./index.html: Cannot change ownership to uid 1001, gid 1001: Operation not permitted
  (igual para todos os ficheiros)
  tar: Exiting with failure status due to previous errors
Causa: o contentor corre com --cap-drop ALL (sem CAP_CHOWN) e o tar a extrair tenta manter o dono original (uid 1001 do runner).
Corrige só esse passo: no tar que extrai dentro do contentor acrescenta --no-same-owner --no-same-permissions (ou, no lado que cria o arquivo, --owner=0 --group=0 --numeric-owner; escolhe uma e explica em 1 linha). Não dês capabilities ao contentor; mantém o --rm, a etiqueta metro.testes=e2e, o --cap-drop ALL e sem socket do docker. Não mexas em mais nada do workflow.
Poupança (obrigatório): lê só o servico.yml (grep pelo job e2e); não corras testes, Docker nem a suite Playwright; sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Commit local com #89, sem push. Resumo final em 3 linhas.
</pasted_content id="9bee">
````

## Sessão 66 — 05/12/2026 11:27 

### 66.1 — 05/12 11:27

````text
<pasted_content id="7633">
Tarefa #109: testes de falha (lista da semana 3, "Todos"). Objetivo: provar que, ao parar o RabbitMQ ou um serviço a meio, nada se perde nem se duplica.

Quero um script deploy/dev/testes-falha/testar.sh, no mesmo estilo de deploy/dev/testes-migracoes/testar.sh e deploy/prod/testes-bluegreen/testar.sh (lê esses dois primeiro e reutiliza o padrão): projeto compose isolado com -p próprio (ex.: metro-falha-$ETIQUETA), --env-file falso gerado pelo script, contentores com a etiqueta metro.testes=falha, e no fim down -v só desse -p explícito (trap). Nunca toca no projeto de dev nem na pasta do runner. Imagens: as da etiqueta SHA ou dev-latest do GHCR (como os outros testes), parametrizável.

Cenários (cada um imprime OK/FALHA e o script termina com "OK n/n"):
a) RabbitMQ parado: gerar N validações aceites com o RabbitMQ parado; arrancá-lo; esperar (com limite); confirmar que a lotação no Core conta exatamente N e que o outbox do Bilhetes ficou vazio.
b) Core morto a meio: publicar/gerar N BilheteValidado, fazer docker kill ao Core a meio do consumo, voltar a arrancá-lo; confirmar lotação = N (sem perdas nem duplicados) e eventos_processados = N.
c) Notificações mortas a meio: gerar uma PerturbacaoAlterada com S subscritores, matar as Notificações a meio, voltar a arrancar; confirmar exatamente S notificações (uma por passageiro e canal).
d) Entrega duplicada: publicar a mesma mensagem (mesmo id_evento) duas vezes; confirmar que o efeito conta uma vez, no Core e nas Notificações.

Para gerar os eventos: prefere a API real (como o simulador e os testes de sistema) se o realm de teste do Keycloak se importar sem passos manuais; se isso tornar o script frágil, escreve diretamente no outbox do produtor (assim testa-se o relay e os consumidores) e justifica em 2 linhas. Confirmações por psql dentro dos contentores do projeto de teste. Tempos de espera com limite e mensagem clara.

Também: deploy/dev/testes-falha/README.md curto (como correr na metro-dev com bundle + nohup, como nas outras provas, e o que cada cenário prova).

Restrições: não alteres código dos serviços (se encontrares um erro real, para e diz-me); não corras Docker nem o script — eu corro na metro-dev; podes correr bash -n e shellcheck se existir. Sem segredos no repositório; nenhuma senha impressa.
Poupança (obrigatório): lê só os dois testar.sh de referência, o docker-compose de dev, os módulos de outbox/consumidores (grep) e os scripts init-db necessários; sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Plano curto, com a lista de ficheiros. Depois de aprovado: commits locais com #109, sem push. Resumo final em 5 linhas.
</pasted_content id="7633">
````

## Sessão 67 — 05/12/2026 11:36 

### 67.1 — 05/12 11:36

````text
Implementa o plano em .planos/109.md (tarefa #109). Segue-o à letra; se algo não bater certo com o código, para e pergunta-me.
Poupança (obrigatório): lê só o plano e os ficheiros que ele indica; não corras Docker nem o script (eu corro na metro-dev); só bash -n e shellcheck se existir; sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Commits locais com #109, sem push. Resumo final em 5 linhas.
````

## Sessão 68 — 05/12/2026 12:02 

### 68.1 — 05/12 12:02

````text
<pasted_content id="2adb">
Tarefa #90: escrever a parte 5 do relatório (estratégia de testes) em docs/relatorio/ (no ficheiro da parte 5 que já existe; mantém o estilo e o PT-PT das partes 4, 6 e 7).

Conteúdo:
1. Pirâmide/níveis de testes e o que cada um garante: unitários (pytest, Vitest), integração com PostgreSQL e RabbitMQ reais, sistema em dev (job da pipeline, depois do deploy), ponta a ponta com Playwright (telemóvel 360x640 e computador 1280x800, RNF-19; conjunto público no CI, conjunto com sessão corrido à mão com credenciais por variáveis de ambiente), e provas de operação (migrações, blue-green/rollback, ativação de produção, testes de falha).
2. Onde corre cada nível (job do servico.yml, ou manual na metro-dev) e o que bloqueia o deploy. Remete para a parte 6 em vez de repetir a pipeline.
3. Cobertura (RNF-18, mínimo 70% por serviço) e números reais: usa SÓ os valores de .planos/90-dados.txt; testes de sistema 47 passed e ponta a ponta 14 passed (run 47513371655).
4. Testes de falha (#109): os 4 cenários, o que provam (outbox, entrega pelo menos uma vez, consumidores idempotentes: eventos_processados e UNIQUE(passageiro, id_evento, canal)), porquê se escreve no outbox diretamente, e o resultado: OK 4/4, "Resumo: N=2000 S=3000 M=36 notif_no_kill_c=0 | a=46s b=42s c=16s d=11s".
5. Idempotência e concorrência testadas (Idempotency-Key na compra, validações duplicadas, entregas duplicadas).
6. Limitações honestas (ex.: testes de falha com eventos escritos no outbox e não pela API; e2e com sessão não corre no CI; o que não foi testado).
Tabela curta: nível | ferramenta | onde corre | quantos testes | o que prova.

Regras: não inventes números nem resultados; o que não conseguires confirmar nos ficheiros fica com um marcador [[FALTA: …]]. Não alteres código nem outras partes do relatório.
Poupança (obrigatório): lê só o ficheiro da parte 5, .planos/90-dados.txt, os READMEs de deploy/dev/testes-falha, deploy/dev/testes-migracoes e deploy/prod/testes-bluegreen, e usa grep no .github/workflows/servico.yml (nomes dos jobs) e nas pastas de testes (contagens); da parte 6 lê só os títulos das secções. Não corras testes, Docker nem scripts. Commit local com #90, sem push. Resumo final em 5 linhas, com a lista dos marcadores [[FALTA]] que ficaram.
</pasted_content id="2adb">
````

## Sessão 69 — 05/12/2026 12:07 

### 69.1 — 05/12 12:07

````text
<pasted_content id="6992">
Preenche os marcadores [[FALTA]] da parte 5 com isto (não inventes mais nada):
- Testes de falha: corridos a 05/12/2026 na metro-dev, com as imagens dev-latest desse dia; digests: core sha256:f7d8a087cea1…, bilhetes sha256:566e80866e42…, notificacoes sha256:529198472d2d… (12 caracteres chegam).
- Testes de mutação: não se fizeram; diz-o nas limitações, sem marcador.
- Testes de carga/desempenho: não se fizeram; diz-o nas limitações, sem marcador.
- Avisos do pytest: retira a menção (não é relevante para a estratégia).
- Provas de operação, cada uma corrida na metro-dev antes do merge do respetivo PR: migrações testar.sh 12/12 (#76); blue-green testar.sh 4/4 (#77); testar-ativacao.sh casos a–f 6/6 em Linux (#106; o caso f, HTTPS, é saltado no Git Bash). Usa o número do PR em vez de datas.
- Ponta a ponta com sessão: 14/14 corridos à mão no portátil (#89), com contas de teste locais e credenciais só por variáveis de ambiente.
- Mantém a nota de que o ESLint passou é inferida? Não: o job "Lint e testes" só fica verde se o lint passar, por isso diz simplesmente que o lint passou.
- Muda o "Responsável" do topo para Diogo.
Se sobrar algum [[FALTA]], lista-o. Faz commit --amend do 7b7dc20 (local, ainda sem push) e resumo em 2 linhas.
</pasted_content id="6992">
````

## Sessão 70 — 05/12/2026 12:15 

### 70.1 — 05/12 12:15

````text
<pasted_content id="429f">
Tarefa #95: escrever a parte 3 do relatório (rastreabilidade) no ficheiro da parte 3 que já existe em docs/relatorio/ (mantém o estilo e o PT-PT das partes 4 a 7).

Conteúdo:
1. Como se garante a rastreabilidade no processo: cada requisito tem issue com critérios de aceitação; ramo e commits com #NN; PR com Refs/Closes #NN e aprovação de outro membro; testes com o nome/ID do requisito quando existe.
2. Matriz por requisito (todos os RF e RNF da parte 1): requisito | issue(s) | PR(s) | testes (ficheiro e nome do teste ou classe) | código (módulo/ficheiro principal) | estado (implementado / parcial / não implementado / fora do âmbito). Agrupa por serviço ou por área.
3. Requisitos não implementados ou parciais, com o motivo numa linha.
4. Como se verifica (ex.: como se encontra, a partir de um RF, o teste e o código; um exemplo completo de ponta a ponta, p. ex. RF-22 compra com Idempotency-Key).

Fontes (só estas): lista de requisitos da parte 1; .planos/95-issues.tsv (número, estado, título) e .planos/95-prs.tsv (PR, título, Refs/Closes); para testes e código usa grep (ex.: grep -rn "RF-[0-9]" nos testes e nos serviços; nomes de módulos em services/*/app e services/web/src). Liga issue→PR pelo Refs/Closes do .tsv.

Regras: não inventes ligações; se um requisito não tiver issue, PR ou teste identificável, escreve "—" e acrescenta-o a uma lista final [[FALTA: …]]. Não alteres código nem outras partes do relatório.
Poupança (obrigatório): não leias ficheiros de código inteiros, só grep; da parte 1 lê só a lista de requisitos; não corras testes, Docker nem scripts. Commit local com #95, sem push. Resumo final em 5 linhas, com quantos requisitos ficaram implementados/parciais/não implementados e a lista dos [[FALTA]].
</pasted_content id="429f">
````


## Sessão 71 — 05/12/2026 12:34
### 71.1 — 05/12 12:34

````text
<pasted_content id="efa0">
Tarefa #113: RF-07 (pesquisa de paragens e linhas por nome, visitante) e RF-14 (histórico de perturbações, só staff). Critérios na issue #113 (gh issue view 113).

Core:
- RF-07: parâmetro opcional q nos endpoints públicos que já listam paragens e linhas (ou endpoint de pesquisa, se encaixar melhor no que existe). Sem distinguir maiúsculas nem acentos, por parte do nome; escapa % e _ ; limita o tamanho de q (ex.: 1–60, senão 422). Prefere não precisar de migração; se for mesmo necessária (ex.: unaccent), só expand-only, num script novo, nunca editando os aplicados.
- RF-14: GET /gestao/perturbacoes/historico (staff), perturbações encerradas, mais recentes primeiro, paginação (limite/página como nos outros endpoints) e filtro opcional linha_id.
Web App: caixa de pesquisa nas páginas de linhas e de paragens (RF-07) e página de staff "Histórico de perturbações" no menu de gestão (RF-14), com a paleta e os componentes que já existem, a 360 px.
Testes: unitários e de integração no Core (o CI corre a integração), Vitest na Web, e um teste Playwright no conjunto público para a pesquisa (atualiza contagens se houver). Inclui RF-07 / RF-14 nos nomes dos testes, para a rastreabilidade.
Relatório: atualiza só as linhas do RF-07 e do RF-14 na matriz de docs/relatorio/03-rastreabilidade.md (estado, issue, testes, código) e tira-os da lista de não implementados e do [[FALTA]].

Primeiro só o plano curto (ficheiros e endpoints); espera pela minha aprovação.
Poupança (obrigatório): lê só os módulos e testes das paragens, linhas e perturbações (grep primeiro), as páginas da Web correspondentes, navegacao.js e api/; só ruff e testes unitários (pytest -q) / npm run lint e npm test; não corras testes de integração, Docker nem scripts de migração; testes essenciais; cobertura ≥70%; sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Commits locais com #113, sem push. Resumo final em 5 linhas.
</pasted_content id="efa0">
````


## Sessão 72 — 05/12/2026 15:16 

### 72.1 — 05/12 15:16

````text
<pasted_content id="9ce4">
Tarefa #115: testes de aceitação para RF-19, RF-63 e RF-64.
1. Lê o texto destes 3 requisitos na especificação (pdftotext -raw do PDF, grep pelos IDs).
2. Para cada um, encontra com grep onde o comportamento já está no código. Se algum NÃO estiver implementado (ou só em parte), para e diz-me antes de escrever código.
3. Escreve um teste por requisito, no nível certo (unitário se der; integração se depender da BD ou do RabbitMQ — o CI corre-os), com o ID no nome (ex.: test_rf19_...). O teste tem de falhar se o comportamento for removido (explica numa linha porquê, sem correr testes de mutação).
4. Atualiza só as linhas de RF-19, RF-63 e RF-64 na matriz de docs/relatorio/03-rastreabilidade.md (estado implementado, issue, teste, código), os totais, e tira-os da lista de parciais e do [[FALTA]].
Não alteres código de produção.
Poupança (obrigatório): só grep e os ficheiros de teste e módulos diretamente envolvidos; só ruff e pytest -q nos unitários; não corras testes de integração, Docker nem scripts; sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Commit local com #115, sem push. Resumo final em 5 linhas.
</pasted_content id="9ce4">
````


## Sessão 73 — 05/12/2026 15:28 

### 73.1 — 05/12 15:28

````text
<pasted_content id="9590">
Tarefa #117: prova de carga para RNF-07 (p95 < 500 ms nas consultas de horários com 50 utilizadores simultâneos) e RNF-08 (p95 < 300 ms por validação).

Quero deploy/dev/testes-carga/testar.sh + script k6 (imagem grafana/k6 com versão fixa), no estilo de deploy/dev/testes-falha/testar.sh: corre na metro-dev contra o ambiente de dev já em execução (portas locais do dev), NUNCA contra produção (recusa se o URL não for localhost/127.0.0.1). Contentor com --rm, etiqueta metro.testes=carga, sem socket do docker.
- RNF-07: 50 VUs durante ~60 s em GET de horários (várias linhas e dias), thresholds p95<500 e taxa de erros <1%.
- RNF-08: POST /validacoes com o cliente validador (client credentials). O segredo vem SÓ de uma variável de ambiente (VALIDADOR_CLIENT_SECRET), nunca impresso nem gravado. Para os códigos de bilhete, propõe a forma mais simples e honesta (ex.: o ficheiro *.codigos usado pelo simulador #87, ou validações recusadas se não houver bilhetes) e explica o que cada opção mede; pergunta-me antes de escolher. Threshold p95<300.
- No fim: uma linha "Resumo:" com p95, p99, pedidos/s e erros de cada cenário, e OK/FALHA por requisito.
- README curto: como correr na metro-dev (bundle + nohup, como nos testes de falha), como obter o segredo do validador sem o mostrar, e porquê só em dev.
Primeiro só o plano curto; espera pela minha aprovação.
Restrições: não alteres código dos serviços; não corras Docker nem k6 (eu corro na metro-dev); só bash -n.
Poupança (obrigatório): lê só deploy/dev/testes-falha/testar.sh e README, o simulador (services/bilhetes/simulador, grep), deploy/dev/keycloak/criar-validador.sh e as rotas de horários e validações (grep); sem provas extra fora do pedido (se achares uma necessária, pergunta-me primeiro). Commits locais com #117, sem push. Resumo final em 5 linhas.
</pasted_content id="9590">
````

## Sessão 74 — 05/12/2026 15:38 

### 74.1 — 05/12 15:38

````text
<pasted_content id="63ab">
Na metro-dev, o dev tem 0 bilhetes (SELECT count(*) FROM bilhetes = 0), por isso o testar.sh recusou. Acrescenta uma semeadura opcional e explícita: CARGA_SEMEAR=<N> (ex.: 1500). Antes da carga, insere N bilhetes simples válidos na base do Bilhetes do dev, com docker exec + psql (as credenciais do próprio contentor, sem as imprimir), numa só transação, imitando exatamente o que a compra grava (mesmas colunas, tipo de bilhete simples existente, código gerado com a mesma regra/formato do serviço — confirma com grep), passageiro 'carga-teste', e escreve esses códigos no ficheiro 600 do mktemp. Imprime só a contagem. Os bilhetes ficam em dev (diz isso no README e no resumo). Sem CARGA_SEMEAR, o comportamento atual mantém-se (recusa com <20).
O ritmo do RNF-08 deve usar no máximo um pedido por código, para que cada validação seja a primeira aceite (com N ≥ ritmo × duração); se N for menor, avisa.
Só bash -n. Commit --amend, sem push. Resumo em 3 linhas.
</pasted_content id="63ab">
````

## Sessão 75 — 05/12/2026 15:42 

### 75.1 — 05/12 15:42

````text
Na metro-dev: "open /dados/codigos.txt: permission denied" — o ficheiro é 600 do utilizador da VM e o contentor do k6 corre com o utilizador da imagem. Corrige o docker run do k6 com --user "$(id -u):$(id -g)" (mantém o ficheiro 600 e o diretório 700; confirma que o diretório do --summary-export continua gravável por esse utilizador). Nada mais muda. Só bash -n. Commit --amend, sem push. Resumo em 1 linha.
````

## Sessão 76 — 05/12/2026 15:47 

### 76.1 — 05/12 15:47

````text
<pasted_content id="faa3">
Acrescenta ao testes-carga, sem mudar o comportamento por omissão:
1) CARGA_PAUSA=<segundos> (omissão 0 = como agora): sleep(CARGA_PAUSA) entre pedidos no cenário dos horários; a linha Resumo passa a mostrar "pausa=Xs" no cenário dos horários.
2) CARGA_CENARIOS=horarios|validacoes|todos (omissão todos): com "horarios" não precisa do segredo nem semeia/lê códigos.
3) Corrige o contador "200 revalidação/recusada=NA" para mostrar 0 quando não houver nenhum.
Atualiza o README (as duas opções e que a medição com pausa é um cenário à parte, nunca substitui o pior caso). Só bash -n. Commit local novo com #117 (não amend), sem push. Resumo em 2 linhas.
</pasted_content id="faa3">
````

## Sessão 77 — 05/12/2026 16:09 

### 77.1 — 05/12 16:09

````text
<pasted_content id="cb7d">
Tarefa #119: relatório — pressupostos na parte 1 e HTTPS (plano B) na 7.6. Não inventes nada; o que não conseguires confirmar fica [[FALTA: …]].

A) Parte 1 (pressupostos): compara a lista de pressupostos da parte 1 com os registados no CLAUDE.md (grep "pressuposto\|A-[0-9][0-9]") e acrescenta os que faltam, com o mesmo formato e numeração seguida. Têm de lá estar, pelo menos:
- âmbito "periodo" das perturbações (A-23 ou o ID que o CLAUDE.md usar) e os outros já com ID no CLAUDE.md;
- os pressupostos da #91 (P-a e P-b no CLAUDE.md);
- #96: uma perturbação numa linha chega aos subscritores da linha e das viagens de hoje dessa linha; uma perturbação de âmbito período notifica todos os subscritores;
- a limitação da #93 (como está no CLAUDE.md);
- janela de validação (24 h / 5 min, como no CLAUDE.md) e a precedência da revalidação (A-03);
- #113: o histórico de perturbações inclui as que passaram o fim previsto sem encerramento; a pesquisa pública só mostra paragens ativas;
- #117: os limites do RNF-07 e RNF-08 são propostas da especificação a confirmar com o docente.
Para cada um: ID, texto curto, origem (issue/PR).

B) Secção 7.6 (docs/relatorio/07-deploy-operacao.md): substitui os marcadores do HTTPS pelo que foi feito:
- o DEI não respondeu aos pedidos de certificado/DNS (o helpdesk só reencaminhou o pedido, sem resposta), por isso seguiu-se o plano B (#106);
- CA privada criada com mkcert no portátil do Diogo (a chave da CA nunca sai de lá); certificado para 10.17.0.204 e metroisjustabus.dei.uc.pt, válido até 4/3/2029; no servidor: fullchain.pem (644), privkey.pem (600), rootCA.pem (644);
- nginx: 443 serve as rotas; 80 redireciona com 301 para HTTPS; 8080 só em 127.0.0.1 (verificações internas); nginx corre com o UID do dono da chave; sem HSTS enquanto o certificado for de uma CA privada;
- url_publico=https://10.17.0.204; urls-cliente-web.sh atualiza os redirect URIs do cliente web no Keycloak em cada arranque (idempotente);
- correção encontrada pelo caminho: CORE_URL das Notificações passou a http://nginx:8080/api/core;
- a primeira ativação do HTTPS recria o nginx uma vez (~2,5 s sem serviço, medido);
- limitações: os browsers só confiam depois de instalar a CA (Chrome e Edge sim, Firefox não, por ter o seu próprio repositório); o curl do Windows precisa de --ssl-no-revoke;
- operação a 05/12: arranque com HTTPS (run 47510617778) e promoções do Core e da Web para 47237e2 (runs 47539738781 e 47539874201), verificadas com /version, 200 na pesquisa e 401 no histórico sem login.
Se a parte 7 tiver tabela de promoções/DORA, acrescenta estas linhas; se faltar algum dado, marcador.

Poupança (obrigatório): lê só a parte 1 (secção dos pressupostos), a parte 7 (grep pelos marcadores e pela 7.6), o CLAUDE.md (grep), deploy/prod/README.md e nginx/conf.d/metro_https.conf (grep); não corras nada. Commit local com #119, sem push. Resumo em 5 linhas, com os [[FALTA]] que sobrarem.
</pasted_content id="cb7d">
````

## Sessão 78 — 05/12/2026 18:17 

### 78.1 — 05/12 18:17

````text
<pasted_content id="9bb1">
Tarefa #123 (passo 2): escrever a parte 8 (análise crítica) e a parte 9 (contribuições) do relatório, nos ficheiros que já existem em docs/relatorio/ (mantém o estilo e o PT-PT das outras partes). Não inventes números: usa só metricas/tarefas.csv, metricas/pipeline.md, metricas/README.md, metricas/notas.md e as figuras em docs/relatorio/figuras/ (referencia-as pelo nome do ficheiro). O que não der para confirmar fica [[FALTA: …]].

Parte 8 (o enunciado pede: esforço, autonomia do agente e intervenção humana, iterações e retrabalho, defeitos e falhas de validação, resultados dos testes e do CI/CD, tarefas representativas; onde o agente foi eficaz, onde falhou ou precisou de intervenção, e que práticas e mecanismos de validação detetaram ou evitaram problemas):
8.1 Dados e método: de onde vêm (tarefas.csv reconstruído a 05/12 a partir do plano e do GitHub, porque o registo contínuo falhou — diz isto com franqueza como falha de processo; regra fixa da autonomia; limites).
8.2 Autonomia e intervenção humana: contagens de autonomia alta/média/baixa (total, por semana e por pessoa) e defeitos_revisao vs defeitos_pipeline, com as figuras.
8.3 Pipeline: execuções, taxa de falha e duração por workflow, promoções e rollbacks (pipeline.md e figuras).
8.4 Onde o agente foi eficaz (exemplos do notas.md: #109 e #113 à primeira; #115 o agente parou ao detetar o RF-19 parcial; provas reprodutíveis em metro-dev).
8.5 Onde falhou ou precisou de intervenção (exemplos 

[… 1870 caracteres omitidos (log ou texto colado) …]
````

## Sessão 79 — 05/12/2026 18:49 
### 79.1 — 05/12 18:49

````text
<pasted_content id="c2b2">
Tarefa #127: em docs/relatorio/09-contribuicoes.md, substitui os três marcadores [[A PREENCHER pelo próprio: …]] pelos textos abaixo, tal como estão (só ajusta a formatação ao resto do ficheiro: o nome como subtítulo ou em negrito, seguido do parágrafo). NÃO escrevas horas nem marcadores de horas: o nome fica sozinho no título. Não alteres mais nada.

Diogo Santos
Responsável pela infraestrutura, pela pipeline e pela operação. Criou as VMs de desenvolvimento e de produção com os runners, a pipeline CI/CD por serviço (cobertura mínima de 70%, testes de sistema e ponta a ponta no CI) e o ID de correlação com logs em JSON. Montou a produção: compose, nginx, segredos, migrações versionadas, promoção com blue-green e rollback, e HTTPS pelo plano B. Fez também o Prometheus e o Grafana, os testes de falha e de carga, e o RF-07 e o RF-14 na onda 3. No relatório escreveu as partes 1, 5, 6, 7 e 8 e reconstruiu as métricas do processo.

Bernardo Esperança
Responsável pelo Core e pelas Notificações. Escreveu as issues da onda 1 do Core, o modelo de dados (horários, viagens e perturbações) e o esqueleto das Notificações. Implementou a consulta da rede e dos horários (RF-03 a RF-08), as perturbações com o evento `PerturbacaoAlterada` pelo padrão outbox (RF-10 a RF-13), a gestão da rede pelo staff (RF-15 a RF-18), a lotação (RF-40 a RF-44), e as subscrições e o envio de notificações sem duplicados (RF-52 a RF-54 e RF-60 a RF-62), com as páginas correspondentes na Web App. Fez os testes de integração do Core e os testes ponta a ponta com Playwright. No relatório escreveu as partes 2 e 3, incluindo a tabela final de rastreabilidade.

Tomás Neto
Responsável pelo Bilhetes, pela identidade e pela base da Web App. Escreveu as issues da onda 1 do Bilhetes e da identidade, montou a base de dados do Bilhetes e configurou o Keycloak (realm, papéis e cliente da Web App). Criou o esqueleto da Web App (React, Vite, ESLint, Dockerfile e pipeline). Implementou os tipos de bilhete (RF-21), a compra com chave de idempotência e o evento `BilheteEmitido` (RF-22 a RF-26), as contas e a validação do token JWT (RF-50 e RF-51), e a validação de bilhetes com o evento `BilheteValidado` (RF-30 a RF-35), com as páginas de login e de compra na Web App e os testes de integração do Bilhetes. No relatório escreveu a parte 4.

Commit local com #127, sem push. Resumo em 1 linha.
</pasted_content id="c2b2">
````

## Sessão 80 — 05/12/2026 19:06 

### 80.1 — 05/12 19:06

````text
<pasted_content id="2a7b">
Corrige agora só estes pontos (commit local #129, sem push, resumo em 5 linhas):
- 3: 08-analise-critica.md:173 ("Imagens públicas no GHCR"): confirmado que as 4 imagens (core, bilhetes, notificacoes, web) são públicas no GHCR. Consequência a escrever: qualquer pessoa pode descarregar as imagens e ver o código dos serviços, apesar de o repositório ser privado; as imagens não contêm segredos (entram em runtime pelo .env e pelos GitHub Secrets, RNF-10). Melhoria futura: torná-las privadas (a metro-dev e a produção já fazem login no GHCR). Tira o "[a confirmar…]". Na linha 161 ("[a rever pelo Diogo]") NÃO mexas: mostra-me a frase completa no resumo.
- 4: tira a nota da linha 3 e o comentário HTML; preenche a tabela 1.7 com as alterações reais aos requisitos, tiradas da parte 3 e da tabela de pressupostos (RF-43 fora do âmbito A-29, RF-55 não implementado, RF-19 parcial, RNF-07 parcial, limites de RNF-07/08 como propostas, pressupostos A-23 a A-34).
- 5, 6, 7: como propuseste (no 6, regista que o passe mensal foi resolvido; no 7, "22 da M1 e 12 novos, 34 no total").
- 8, 9, 10, 11: confirma no código (grep em e2e/publico.spec.js, deploy/dev/testes-migracoes/testar.sh, deploy/prod/testes-bluegreen/testar-ativacao.sh, .github/workflows/servico.yml, deploy/dev/migrar.sh, deploy/prod/arrancar.sh) e alinha TODAS as partes com o valor real. Se o número mudou ao longo do tempo (ex.: 7→8 testes públicos com a #113; 10→12 casos de migrações), diz o valor final e, onde fizer sentido, "à data de X era Y".
- 12: na 6.6 acrescenta que os números são de 02/12 e remete para a 8.3; na 8.3 identifica, a partir de metricas/dados/runs.json, as falhas posteriores a 02/12 (id, data, workflow) e diz quais são provas pedidas e quais são falhas reais (ex.: o tar da #89).
- 13: o historico-promocoes.jsonl tem dois campos contados à parte: "resultado" (14 sucesso, 2 rollback = 16 registos) e "acao" (12 troca, 1 rollback_manual). Reescreve a 8.3 com esta distinção e alinha as partes 6 e 7 dizendo que são retratos de 02/12 e de 05/12.
- 14, 15, 16: acrescenta as datas ("à data de 01/12"; a parte 4 e o anexo cobrem até 01/12, a parte 8 até 05/12; usa "semana de 30/11 a 06/12").
- 26, 27, 28, 29: atualiza para o estado atual (HTTPS ativo desde 05/12, 443 com 80 a redirecionar, Core e Web em 47237e2; blue-green ativo e migrações automáticas; o ruleset não exige a pipeline).
- 30, 31, 32: o README do relatório passa a dizer parte 5 = Diogo e parte 8 = Diogo; na parte 9, o Bernardo fez "RF-03 a RF-06 e RF-08" (o RF-07 e o RF-14 foram do Diogo na onda 3) — corrige :10 e :19 em conformidade.
Não mexas ainda nos pontos 1, 2, 17 a 25, 33 a 36.
</pasted_content id="2a7b">
````

### 80.2 — 05/12 19:14

````text
<pasted_content id="2a7b">
Mais três correções (commit --amend, sem push, resumo em 2 linhas):
- Ponto 5: apaga a frase de 02-design.md:251 "O responsável pelo resto do serviço na onda 2 ainda não foi decidido pelo grupo" (o serviço está completo).
- 08-analise-critica.md:161: apaga "[a rever pelo Diogo] Rascunho feito a partir do que está registado no repositório e nos PRs." e mantém só "As limitações que resultam de decisões de design (outbox, relay, aud do token) estão na secção 2.6."
- 09-contribuicoes.md: "lotação (RF-40 a RF-44)" passa a "lotação (RF-40 a RF-42 e RF-44)".
As linhas desatualizadas do 02-design.md (178, 298, 418, 451, 547, 549) ficam para a próxima tarefa.
</pasted_content id="2a7b">
````

## Sessão 81 — 05/12/2026 19:18 

### 81.1 — 05/12 19:18

````text
<pasted_content id="055d">
Tarefa #131: atualizar docs/relatorio/02-design.md ao estado final do sistema (05/12). Hoje é um retrato de 01/12. Não inventes: confirma cada facto no código com grep.
Corrigir pelo menos:
- 2.0/introdução (l.5) e l.45 (frase duplicada): Bilhetes e Notificações completos, não "esqueleto"/"onda 2".
- l.178 e afins: lotação (RF-40 a RF-42 e RF-44) implementada; RF-43 fora do âmbito (A-29).
- 2.2.2/2.2.3 (l.236-253): modelo de dados do Bilhetes com validações, outbox e o que mais existir em init-db-bilhetes/; Notificações com subscrições, preferências, notificações e eventos processados (init-db-notificacoes/). Lista as tabelas a partir dos scripts SQL.
- l.262-263: nginx com 443 (HTTPS, plano B) e 80 a redirecionar; remete para 7.6.1.
- l.288, 298, 418, 451, 547, 549: eventos e consumidores atuais — PerturbacaoAlterada, BilheteEmitido, BilheteValidado, HorarioAlterado, RedeAlterada (confirma nomes e routing keys), consumidores core.lotacao e notificacoes.eventos, com a deduplicação de cada um. Retira "ainda não existe"/"ainda não há consumidores"; alinha a frase do passageiro_id (l.547).
- l.339: frase do OpenAPI duplicada.
- 2.4.3 (l.375-381): tabela de endpoints de cada serviço a partir dos decoradores de rota (grep "@app\.(get|post|put|patch|delete)" em services/*/app/main.py), com método, caminho, papel exigido (público/passageiro/staff/validador).
- 2.3.4 (l.314-333): o diagrama e o texto da promoção passam a blue-green (remete para 7.2/7.3).
Mantém a estrutura e o estilo; não mexas noutras partes. Primeiro só o plano curto (lista do que muda por secção); espera pela minha aprovação.
Poupança: lê só a parte 2 por secções e usa grep no código (não leias ficheiros inteiros). Não corras nada. Commit local com #131, sem push. Resumo final em 5 linhas.
</pasted_content id="055d">
````

## Sessão 82 — 05/12/2026 19:33

### 82.1 — 05/12 19:33

````text
<pasted_content id="a9e1">
Tarefa #133: tirar os 16 marcadores "[a completar pelo Tomás/Diogo]" de docs/relatorio/04-processo-ia.md (linhas ~22, 24, 26, 67, 79, 116, 129, 148, 152, 173, 179, 181, 204, 206, 212, 214, 216) e o link para anexo-memorias-agente.md (l.63), que não existe.
Primeiro, em plan mode: para cada marcador, mostra a frase onde está, o texto proposto e a fonte (ficheiro do repositório ou um dos factos abaixo). Não escrevas nada sem fonte; se não houver, propõe retirar a frase.
Factos do processo que podes usar (confirmados pelo grupo):
- Agente: Claude Code no portátil; Sonnet para implementar e Opus em plan mode para planear as tarefas de maior risco (ex.: #76, #77, #106, #109); /clear entre tarefas; planos guardados em .planos/NN.md (local, excluído pelo .git/info/exclude).
- Supervisão: plan mode com revisão humana do plano antes de implementar; aprovação manual de cada edição ("manually approve edits"), nunca auto mode; comandos com segredos nunca dentro da sessão do agente (read -s no terminal do humano); o agente faz só commits locais e o humano faz o push e o PR.
- Prompts: cada prompt termina com um bloco "Poupança" (o que ler, que testes correr, sem Docker no ambiente do utilizador, cobertura ≥70%, resumo em N linhas, commit local com #NN), porque as primeiras tarefas gastavam muitos tokens.
- Apoio: um assistente Claude em conversa (claude.ai) foi usado para preparar os prompts, rever os planos e resumos do Claude Code e guiar os passos manuais (VPN, metro-dev, produção). Não tinha acesso ao repositório.
- Provas fora do agente: provas pesadas (migrações, blue-green, falhas, carga) corridas pelo humano na metro-dev, não pelo agente.
- Memórias: as memórias do Claude Code ficam no portátil, fora do repositório; a parte 4 descreve-as em texto em vez de as anexar.
4.8 Reflexão: escreve 3 parágrafos curtos a partir das conclusões da 8.8 (o que funcionou, o que falhou, o que faríamos diferente), coerentes com ela, com remissão para a 8.8.
Mantém o período "até 01/12" onde a parte o diz; onde o texto falar da evolução até ao fim, acrescenta o que mudou depois (Opus em plan mode, bloco de poupança, provas na metro-dev).
Poupança: lê só a parte 4 e, com grep, o CLAUDE.md, prompts/ e a 8.8. Não corras nada. Depois de eu aprovar: commit local #133, sem push, resumo em 5 linhas.
</pasted_content id="a9e1">
````
