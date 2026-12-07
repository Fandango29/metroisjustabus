# 5. Testes e verificação

> Responsável: Diogo. O enunciado pede: testes unitários, de integração, de sistema e de aceitação, verificação das interações entre componentes, análise estática e outras técnicas usadas para validar artefactos gerados por IA.

## 5.1 Estratégia de testes por nível

Os testes estão organizados por níveis, do mais barato e rápido (muitos testes, sem dependências) ao mais caro (poucos testes, com o sistema inteiro). Cada nível prova uma coisa que o anterior não consegue provar. Cada teste tem o ID do requisito no nome (por exemplo `test_rnf03_pedidos_iguais_em_paralelo_criam_um_bilhete`), o que liga os testes à rastreabilidade da parte 3.

| Nível | Ferramenta | Onde corre | Quantos testes | O que prova |
| --- | --- | --- | --- | --- |
| Unitários (Python) | pytest, com o repositório em memória | Job "Lint e testes" do `servico.yml`, em todos os pushes | Incluídos nos totais do pytest (ver 5.5) | Regras de negócio, validação dos pedidos, autenticação (tokens gerados nos testes, sem Keycloak), envelope e relay |
| Unitários (Web App) | Vitest (jsdom) | Job "Lint e testes", serviço `web` | 460 | Componentes, páginas, `api/cliente.js`, utilitários (preços em cêntimos, horas de Lisboa), tema |
| Integração | pytest, marcador `integracao`, com PostgreSQL 16.16 e RabbitMQ 4.1.8 reais e descartáveis | Job "Lint e testes" do Core, do Bilhetes e das Notificações | 127 funções no Core, 74 no Bilhetes, 23 nas Notificações (contagem de `def test_` em `tests/integracao/`) | SQL real, transações, restrições UNIQUE, trincos, concorrência, outbox e relay com o broker real |
| Sistema | pytest + httpx (`tests-sistema/`) | Job "Testes de sistema em dev", depois do deploy, só na `main` | 13 funções, 47 casos executados | O serviço publicado na metro-dev responde: `/health`, `/version` com o SHA do run, consultas públicas, SPA, `/config.json`, 401 sem token válido |
| Ponta a ponta | Playwright 1.65.2, projetos `telemovel` (360×640) e `computador` (1280×800) | Conjunto `publico`: job "Testes ponta a ponta em dev" (só `web`, só `main`). Conjuntos com sessão: à mão, no portátil | 8 públicos (16 execuções, 2 projetos); 4 do passageiro e 3 do staff com sessão | Fluxos do utilizador no browser, título, menu e ausência de deslocamento horizontal a 360 px (RNF-19) |
| Carga | k6 1.5.0 (`deploy/dev/testes-carga/`) | À mão, na metro-dev, contra o ambiente de dev | 2 cenários de referência (horários, validações) mais 1 de horários com pausa | O p95 das consultas de horários (RNF-07) e das validações (RNF-08) sob carga |
| Provas de operação | Scripts bash com projetos compose próprios | Migrações: job "Lint e testes". Blue-green, ativação e falha: à mão (portátil ou metro-dev) | Migrações 12 casos; blue-green 4 (a, b1, b2, c); ativação 6 (a a f); falha 4 (a a d) | Os mecanismos de deploy e de recuperação fazem o que dizem, fora de produção |

### Unitários

Nos serviços Python, os testes unitários correm sem base de dados: sem `DATABASE_URL`, o repositório usa o módulo `app/dados.py` em memória. A fixture `dois_modos` (Core) permite correr a mesma função em memória e na base e comparar os resultados, o que mantém as duas implementações coerentes. Os tokens JWT são emitidos nos próprios testes (`tests/tokens.py`, par RSA gerado no arranque), por isso a validação de `alg`, `iss`, `typ`, `azp`, expiração e papéis é testada sem Keycloak. O relógio é uma fixture (`relogio`), o que permite testar a validade dos bilhetes e a mudança de hora.

Na Web App, o Vitest corre todo o `src/` em jsdom. Há testes que verificam regras de segurança do próprio código (por exemplo, o `estilos.test.js` falha se o `app.css` tiver uma cor literal fora do tema).

### Integração

Os testes de integração correm contra um PostgreSQL e um RabbitMQ reais, descartáveis, numa rede própria sem portas publicadas, com passwords geradas no job e removidos no fim, também quando falham. Antes de cada teste, o esquema é recriado com os scripts reais de `deploy/dev/init-db*`, os mesmos que o `migrar.sh` aplica em dev e em produção. A fixture recusa apagar o esquema noutra base que não a de testes.

Sem `TESTES_DATABASE_URL`, estes testes são saltados (para que o pytest corra no portátil sem Docker). Com a base mas sem o broker, os testes do relay **falham** em vez de serem saltados, para que um RabbitMQ em falta não passe despercebido na pipeline. Para simular a queda do broker, o teste liga o relay por um proxy TCP seu e fecha-o; o contentor do broker nunca é tocado.

### Sistema

Os testes de sistema correm numa imagem própria (`python:3.13.18-slim`), com `--network host --read-only --cap-drop ALL` e sem segredos, depois do deploy na metro-dev. São só leituras e sem login, para não deixarem dados no ambiente de dev. Confirmam, em particular, que o `/version` devolve o SHA do run que acabou de fazer o deploy, ou seja, que o que está a correr é o que foi testado.

### Ponta a ponta

O Playwright corre cada teste nos dois tamanhos de ecrã pedidos pela RNF-19. A verificação comum (`e2e/apoio.js`) confere o `h1`, a ausência de deslocamento horizontal e o menu. O conjunto `publico` corre no CI; os conjuntos `sessao-passageiro` e `sessao-staff` só correm no portátil, porque o login com `keycloak-js` exige um contexto seguro (HTTPS ou `localhost`) e a metro-dev serve por HTTP. As credenciais vêm de variáveis de ambiente (`E2E_PASSAGEIRO_*`, `E2E_STAFF_*`) e esses conjuntos correm sem trace nem vídeo, para não guardarem a sessão.

### Provas de operação

São scripts que provam os mecanismos de deploy e de recuperação, sempre num projeto compose próprio, com `--env-file` falso, passwords geradas, bases em tmpfs e uma label `metro.testes=<etiqueta>` que permite apagar restos de execuções interrompidas. Nunca usam o projeto de dev nem a produção.

- **Migrações** (`deploy/dev/testes-migracoes/testar.sh`, 12 casos): o `migrar.sh` contra bases vazias do Core, do Bilhetes e das Notificações, com cópias dos scripts reais. Corre no job de testes dos serviços com `init_db_testes` (Core, Bilhetes e Notificações).
- **Blue-green** (`deploy/prod/testes-bluegreen/testar.sh`): com tráfego contínuo pelo nginx, (a) troca A → B com linhas novas no outbox durante a troca; (b1) troca para uma imagem que nunca fica saudável, em que a troca falha e o nginx não muda; (b2) troca com `--simular-falha` e rollback automático; (c) rollback manual.
- **Ativação de produção** (`deploy/prod/testes-bluegreen/testar-ativacao.sh`): parte do estado da produção antes da ativação (commit `56eae29`) e prova (a) a ativação, (b) uma troca como o workflow a faz, (c) um novo arranque com os SHAs em produção, (d) a falha na ativação, (e) a recusa de um SHA anterior à #76 e (f) o HTTPS (#106). Os dados são semeados por `psql` e guarda-se um hash por tabela antes da ativação.
- **Falha** (`deploy/dev/testes-falha/testar.sh`): ver 5.2.

### Onde corre e o que bloqueia o deploy

A pipeline está descrita na parte 6 (6.1 e 6.2); aqui fica só o que cada nível bloqueia:

- O job "Lint e testes" (cópias partilhadas iguais, `promtool`, migrações, lint, testes unitários e de integração com cobertura mínima) bloqueia o build da imagem e, portanto, o deploy em dev: o job "Build e publicação da imagem" tem `needs: testes`.
- Os testes de sistema e os ponta a ponta correm **depois** do deploy em dev (`needs: deploy-dev`): não impedem esse deploy, mas um run com eles a falhar não é verde, e a promoção para produção exige um run com sucesso do `ci-cd-<serviço>.yml` para o SHA (parte 6, 6.3 e 6.5).
- As provas de blue-green, ativação e falha correm à mão: não bloqueiam nada automaticamente.

## 5.2 Interações entre componentes e cenários de falha

As interações entre serviços são de dois tipos (parte 2): REST síncrono (Notificações → Core, para resolver os alvos indiretos) e eventos pelo RabbitMQ (Core e Bilhetes publicam; Core e Notificações consomem). A garantia pretendida é a de `docs/convencao-eventos.md`: outbox na mesma transação da escrita, entrega pelo menos uma vez e consumidores idempotentes.

O que testa cada parte desta cadeia:

| Parte | Teste | O que prova |
| --- | --- | --- |
| Escrita no outbox | `test_integracao_outbox.py` (Core), `test_integracao_rf22_outbox.py` (Bilhetes) | O evento só existe se a transação da escrita for confirmada; repetições e chaves reutilizadas não escrevem |
| Relay → broker | `test_integracao_rabbitmq.py` (Core e Bilhetes, cópias iguais) | Publicação com publisher confirms, só as confirmadas ficam marcadas; broker em baixo e de volta |
| Consumidor da lotação | `test_integracao_lotacao.py` | Um `id_evento` conta uma vez (`eventos_processados`), também com pedidos ao mesmo tempo |
| Consumidor das notificações | `test_integracao_rf60_rf62.py` | Uma notificação por passageiro, evento e canal, também com o evento repetido e em simultâneo |
| Cadeia completa com falhas | `deploy/dev/testes-falha/testar.sh` (#109) | Ver abaixo |

### Testes de falha (#109)

Os testes de integração provam cada peça; os testes de falha provam a cadeia inteira (produtor → outbox → relay → RabbitMQ → consumidor) com as imagens publicadas no GHCR, quando um componente para ou morre a meio. Correm só na metro-dev, num projeto compose próprio, sem portas publicadas e com as bases em tmpfs.

| Caso | O que faz | O que prova |
| --- | --- | --- |
| a | Para o RabbitMQ, escreve `N` eventos `BilheteValidado` e volta a arrancá-lo | Os eventos esperam no outbox e são todos contados, uma vez cada (outbox) |
| b | Com o Core parado, enche a fila `core.lotacao`; arranca o Core e mata-o com SIGKILL a meio | Nenhuma validação se perde nem conta duas vezes: as que não foram confirmadas voltam (pelo menos uma vez) e as já contadas são ignoradas (`eventos_processados`) |
| c | Cria `S` subscrições, metade com os canais `app` e `email`; mata as Notificações a meio da transação de uma perturbação | Exatamente `S + S/2` notificações, uma por passageiro e canal (`UNIQUE (passageiro_id, id_evento, canal)`) |
| d | Volta a publicar o mesmo evento (`publicado_em = NULL` no outbox) | Uma entrega duplicada não muda o efeito: ocupação 1 e 5 notificações |

**Porquê escrever os eventos diretamente no outbox.** Gerar 2000 validações pela API exigia o Keycloak, o cliente `validador` e passageiros com bilhetes comprados. Os eventos são escritos no `outbox` do produtor com o envelope de `app/envelope.py` (o mesmo código que a aplicação usa), o que isola o que o teste quer provar: relay → broker → consumidor. A escrita do outbox na transação da compra ou da validação está coberta pelos testes de integração da tabela anterior.

**Resultado** (metro-dev, com `N = 2000` e `S = 3000`):

```
OK 4/4
Resumo: N=2000 S=3000 M=36 notif_no_kill_c=0 | a=46s b=42s c=16s d=11s
```

- `M=36` é a ocupação contada no instante do SIGKILL do caso b: o Core morreu depois de contar 36 das 2000 validações, ou seja, de facto a meio. Depois de reiniciar, a ocupação chegou às 2000 (sem perdas nem duplicados).
- `notif_no_kill_c=0` é o número de notificações confirmadas no instante do SIGKILL do caso c: a transação da perturbação estava aberta e não deixou nada a meio. Depois de reiniciar, o total foi exatamente `S + S/2 = 4500`.
- Os tempos (`a=46s` … `d=11s`) são a duração de cada caso.

Execução de 05/12/2026 na metro-dev, com as imagens `dev-latest` desse dia (`FALHA_TAG`), com os digests:

| Imagem | Digest |
| --- | --- |
| Core | `sha256:f7d8a087cea1…` |
| Bilhetes | `sha256:566e80866e42…` |
| Notificações | `sha256:529198472d2d…` |

## 5.3 Análise estática e cobertura

### Análise estática

| Verificação | Onde | Resultado nos runs da 5.5 |
| --- | --- | --- |
| `ruff check .` (Python) | Job "Lint e testes" do Core, do Bilhetes e das Notificações | `All checks passed!` nos três |
| ESLint (`npm run lint`) | Job "Lint e testes" da Web App | Passou (o job "Lint e testes" só fica verde se o lint passar) |
| `scripts/verificar-copias.sh` | Primeiro passo do job "Lint e testes" | Falha a pipeline se uma das cópias partilhadas (`autenticacao.py`, `observabilidade.py`, `metricas.py`, `envelope.py`, `relay.py` e os seus testes) divergir entre serviços |
| `promtool check config`, `check rules`, `test rules` | Job "Lint e testes" | Valida a configuração do Prometheus e testa a regra de alerta `TaxaDeErros5xxAlta` |

A verificação das cópias evita que uma alteração (feita à mão ou pelo agente) fique aplicada só a um dos serviços.

### Cobertura (RNF-18)

O mínimo é 70% por serviço, medido pelo pytest-cov (pasta `app/`, com `--cov-fail-under=70`) e pelo Vitest (`@vitest/coverage-v8`, todo o `src/`, limites em `vite.config.js`). A pipeline falha abaixo do limite e escreve a percentagem no resumo do job. A regra do projeto é acrescentar testes quando a cobertura desce, nunca baixar o limite nem excluir ficheiros. No Core, no Bilhetes e nas Notificações a cobertura inclui os testes de integração.

| Serviço | Run | Instruções | Não cobertas | Cobertura |
| --- | --- | --- | --- | --- |
| Core | 47366545978 | 2133 | 19 | 99% |
| Bilhetes | 47513371712 | 1242 | 9 | 99% |
| Notificações | 47513371549 | 837 | 12 | 99% |

| Web App (run 47513371655) | Instruções | Ramos | Funções | Linhas |
| --- | --- | --- | --- | --- |
| Todos os ficheiros | 94,27% | 88,29% | 96,68% | 94,64% |

Uma cobertura alta mostra que o código foi executado, não que está certo. Por isso a regra do projeto ("Quando uma tarefa está feita", no `CLAUDE.md`) pede também testes dos casos de erro. Não se fizeram testes de mutação (ver as limitações, 5.5).

## 5.4 Desempenho e outras técnicas

### Idempotência e concorrência

Como a entrega é pelo menos uma vez e os clientes podem repetir pedidos, a idempotência é testada em todos os pontos de escrita, sempre com a base real e, quando importa, com pedidos em paralelo:

| Situação | Mecanismo | Testes (exemplos) |
| --- | --- | --- |
| Compra repetida com a mesma `Idempotency-Key` (RF-23, RNF-03) | `UNIQUE (passageiro_id, chave_idempotencia)` + `ON CONFLICT DO NOTHING` | `test_rnf03_pedidos_iguais_em_paralelo_criam_um_bilhete`, `test_rnf03_compras_iguais_em_paralelo_um_bilhete_e_um_evento`, `test_rf23_mesma_chave_outro_tipo_da_409_na_base`, `test_rf23_dois_passageiros_com_a_mesma_chave_dois_bilhetes` |
| Validação repetida ou duplicada (RF-33) | `UNIQUE (validador_id, chave_idempotencia)`, `UNIQUE (bilhete_id, viagem_id, data_servico)` e `FOR UPDATE` no bilhete | `test_rnf03_mesma_chave_em_paralelo_uma_validacao`, `test_rnf03_simples_em_duas_viagens_ao_mesmo_tempo_so_uma_aceite`, `test_rf33_mesma_chave_em_bilhetes_diferentes_em_paralelo_uma_e_409` |
| Evento `BilheteValidado` entregue duas vezes (RF-44) | `eventos_processados` | `test_rf44_pedidos_ao_mesmo_tempo_com_o_mesmo_id_evento_contam_uma_vez`, `test_rf41_validacoes_diferentes_ao_mesmo_tempo_somam_todas` |
| Evento do Core entregue duas vezes às Notificações (RF-62) | `UNIQUE (passageiro_id, id_evento, canal)` | `test_rf62_evento_repetido_e_em_simultaneo_cria_uma_so_por_canal` |
| Subscrição repetida (RF-52) | `UNIQUE` + `ON CONFLICT DO NOTHING` | `test_rf52_pedidos_iguais_ao_mesmo_tempo_dao_uma_so_subscricao` |
| Criação concorrente na rede (RF-15) | `INSERT … ON CONFLICT (id) DO NOTHING` | `test_rnf03_criar_a_mesma_paragem_ao_mesmo_tempo_da_conflito_sem_erro` |

O caso d dos testes de falha (5.2) prova o mesmo à escala do sistema, com uma publicação repetida pelo relay.

### Desempenho

A prova de carga (#117) usa o k6 1.5.0 e está em `deploy/dev/testes-carga/` (`carga.js`, `testar.sh`). Correu na metro-dev a 05/12/2026, no ambiente de dev (imagens `dev-latest`), com o k6 na mesma VM que os serviços.

| Cenário | Carga | p95 | p99 | Pedidos/s | Erros | Limite | Resultado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Horários, pior caso | 50 VUs sem pausa, 60 s | 519,3 ms | 597,4 ms | 126,8 | 0% | p95 < 500 ms (RNF-07) | **Falha**, por 19 ms |
| Horários com pausa de 1 s | 50 VUs, 60 s | 87,5 ms | 266,6 ms | 49,2 | 0% | p95 < 500 ms (RNF-07) | OK (cenário à parte; não substitui o pior caso) |
| Validações | 20/s, 60 s, 1500 bilhetes semeados, passageiro `carga-teste`; cada validação é a primeira de um bilhete | 25,4 ms | 74,8 ms | 20,4 | 0; 1201 aceites (201) | p95 < 300 ms (RNF-08) | OK |

Limitações destes números:

- O k6 corre na mesma VM pequena que os serviços, por isso disputa o CPU com eles.
- O pior caso não tem tempo de reflexão entre pedidos.
- Os limites são propostas da especificação, a confirmar com o docente.
- Não se otimizou o horário (melhoria futura: cache ou índice).
- Os bilhetes semeados para as validações ficam em dev.

### Validação de artefactos gerados por IA

A estratégia de testes foi também o principal controlo sobre o código gerado pelo agente (parte 4): os testes com o ID do requisito no nome permitem confirmar que cada critério de aceitação tem um teste; a regra "nunca apagar ou desativar testes para a pipeline passar" e a de "não baixar o limite de cobertura" impedem que a pipeline fique verde por omissão; e as provas de operação correm sempre em projetos isolados, para que um erro do agente num script destrutivo não toque no ambiente de dev nem na produção.

## 5.5 Resultados

Resultados dos runs de referência da pipeline na `main` (números retirados dos logs desses runs):

| Serviço | Run | Lint | Testes unitários + integração | Cobertura | Sistema | Ponta a ponta |
| --- | --- | --- | --- | --- | --- | --- |
| Core | 47366545978 | `ruff`: sem problemas | 941 passed (38,34 s) | 99% | 47 passed | — |
| Bilhetes | 47513371712 | `ruff`: sem problemas | 719 passed (20,78 s) | 99% | 47 passed | — |
| Notificações | 47513371549 | `ruff`: sem problemas | 248 passed (12,45 s) | 99% | 47 passed | — |
| Web App | 47513371655 | ESLint: passou | 460 passed (Vitest) | 94,27% (instruções) | 47 passed | 14 passed (19,6 s) |

Os 14 testes ponta a ponta deste run (05/12, antes da #113) são os 7 que o conjunto `publico` tinha nessa altura, em cada um dos dois projetos (`telemovel` e `computador`). Com o teste do RF-07 (#113, integrada a 05/12 às 13:19 UTC) o conjunto tem **8 testes, 16 execuções**: é o valor final (`services/web/e2e/publico.spec.js`). Os testes de sistema correm em cada run e verificam o ambiente de dev inteiro, por isso o total é o mesmo nos quatro.

Provas de operação:

| Prova | Resultado |
| --- | --- |
| Migrações (12 casos) | Passam nos runs acima do Core, do Bilhetes e das Notificações (o passo corre antes dos testes no mesmo job). O `testar.sh` deu também 12/12 na metro-dev antes do merge (#76) |
| Testes de falha (4 casos) | `OK 4/4` (ver 5.2) |
| Blue-green (4 casos) | `testar.sh`: 4/4 na metro-dev antes do merge (#77) |
| Ativação de produção (6 casos) | `testar-ativacao.sh`: casos a a f, 6/6 em Linux, na metro-dev antes do merge (#106). No Git Bash o caso f (HTTPS) é saltado |
| Conjuntos ponta a ponta com sessão (7 testes) | 14/14 (os 7 nos dois projetos), corridos à mão no portátil (#89), com contas de teste locais e credenciais só por variáveis de ambiente |

### Limitações

- **Testes de falha sem a API.** Os eventos são escritos diretamente no outbox; a escrita pela API (compra e validação) está provada pelos testes de integração, mas não numa só execução com a cadeia inteira a partir do pedido HTTP.
- **Ponta a ponta com sessão fora do CI.** Os fluxos do passageiro e do staff com login (compra, os meus bilhetes, gestão) só correm no portátil e dependem de alguém os correr; uma regressão nessas páginas não faz falhar a pipeline. A causa é a metro-dev não ter HTTPS.
- **Provas de operação manuais.** O blue-green, a ativação e os testes de falha não correm na pipeline; só provam o estado do código na altura em que foram corridos.
- **Sistema só com leituras.** Os testes de sistema não fazem login nem escrevem; as escritas em dev só são verificadas pelos testes de integração e pelos ponta a ponta com sessão.
- **Sem testes de mutação.** Não se fizeram; não há prova sistemática de que os testes falham quando o comportamento é removido (ver 5.3).
- **Validação pelo Keycloak real.** A autenticação nos testes Python usa tokens gerados nos testes; o Keycloak real só entra nos ponta a ponta com sessão e nas verificações manuais.
- **Cobertura da Web App.** A cobertura de ramos (88,29%) é a mais baixa; acima do limite, mas com caminhos de erro não exercitados.
- Sem testes de segurança automáticos (por exemplo, análise de dependências com pip-audit/npm audit ou das imagens); fica como melhoria futura.
