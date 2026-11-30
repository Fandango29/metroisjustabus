# 2. Design do sistema

> Responsável: Bernardo. O enunciado pede: modelos de domínio e de dados, arquitetura, responsabilidades dos componentes, interfaces, mecanismos de comunicação, e as decisões de arquitetura com os seus compromissos.

O sistema tem três serviços Python (Core, Bilhetes, Notificações) e uma Web App React, cada serviço com a sua base PostgreSQL. A Web App só chama as APIs por HTTP, através de um nginx que é a única porta exposta em produção. Entre serviços, os eventos passam pelo RabbitMQ, publicados pelo padrão outbox. A identidade e os papéis são do Keycloak. Nesta fase, o Core está completo para a consulta da rede, dos horários e das perturbações (RF-01 a RF-06, RF-08, RF-10 a RF-13). O Bilhetes e as Notificações têm o esqueleto, a base e a pipeline, e as funcionalidades chegam na onda 2.

## 2.1 Modelo de domínio

Os conceitos e as relações, sem pormenores de armazenamento (esses estão na 2.2).

```mermaid
classDiagram
    direction LR
    Linha "1" --> "1..*" ParagemNaLinha : percurso, por ordem
    ParagemNaLinha "*" --> "1" Paragem
    Linha "1" --> "*" Viagem : viagens planeadas
    Viagem "*" --> "1" TipoDeDia : circula em
    Calendario "*" --> "1" TipoDeDia : exceções (feriados)
    Viagem "1" --> "1..*" Passagem : hora prevista em cada paragem
    Perturbacao "*" --> "0..1" Linha : âmbito linha
    Perturbacao "*" --> "0..1" Paragem : âmbito paragem
    Perturbacao "*" --> "0..1" Viagem : âmbito viagem
    Perturbacao "1" --> "*" Paragem : não servidas (desvio)
    TipoDeBilhete "1" --> "*" Bilhete
    class Perturbacao {
        tipo: atraso | cancelamento | desvio | outro
        âmbito: linha | paragem | viagem | período
        início, fim previsto, encerrada em
    }
    class Viagem {
        partida (dia de serviço)
        ativa
    }
    class Bilhete {
        código, estado
        viagens restantes
    }
```

- **Linha e paragem.** Uma linha tem um percurso com as paragens por ordem; uma paragem pode ser servida por várias linhas. As linhas desativam-se, nunca se apagam (A-15).
- **Viagem planeada** (A-02, A-05): uma partida de uma linha num tipo de dia, com a hora prevista em cada paragem do percurso (a passagem).
- **Tipo de dia e calendário** (A-07): o horário de uma data é o do seu tipo de dia (dia útil, sábado, domingo ou feriado), dado pelo dia da semana ou por uma exceção do calendário.
- **Dia de serviço** (A-17): as viagens depois da meia-noite pertencem ao dia de serviço anterior (a viagem das 24:30 de sexta parte no sábado às 00:30).
- **Perturbação** (RF-08, RF-10): tem um tipo, que define o efeito nas viagens (atrasada, cancelada, desviada), e um âmbito, que define as viagens afetadas. Um desvio pode deixar paragens por servir (A-08).
- **Tipo de bilhete e bilhete** (A-01): do serviço Bilhetes (2.2.2). Validação, lotação, subscrição e notificação: [a completar pelo Bernardo quando a onda 2 os definir].

## 2.2 Modelo de dados (uma base de dados por serviço)

Cada serviço tem a sua base PostgreSQL 16 (`core-db`, `bilhetes-db`, `notificacoes-db`, e `keycloak-db` em produção), e nenhum serviço lê a base de outro. O esquema está só em `deploy/dev/init-db*/`: a produção copia estes scripts no arranque (`deploy/prod/arrancar.sh`), e os testes de integração do Core recriam o esquema com eles antes de cada teste.

### 2.2.1 Core

O Core guarda a rede, os horários, as perturbações e o outbox dos eventos. Scripts: `deploy/dev/init-db/01-rede.sql`, `02-horarios-perturbacoes.sql` e `03-linhas-ativas.sql`.

```mermaid
erDiagram
    linhas ||--o{ linha_paragens : "tem, por ordem"
    paragens ||--o{ linha_paragens : "aparece em"
    linhas ||--o{ viagens : "tem"
    tipos_dia ||--o{ viagens : "circula em"
    tipos_dia ||--o{ calendario_excecoes : "aplica-se a"
    viagens ||--|{ viagem_horas : "passa em"
    linha_paragens ||--o{ viagem_horas : "ordem da paragem"
    perturbacoes ||--o{ perturbacao_paragens_nao_servidas : "não serve"
    paragens ||--o{ perturbacao_paragens_nao_servidas : "não servida"

    linhas {
        varchar id PK
        varchar nome
        boolean ativa
    }
    paragens {
        varchar id PK
        varchar nome
    }
    linha_paragens {
        varchar linha_id PK, FK
        integer ordem PK
        varchar paragem_id FK
    }
    tipos_dia {
        varchar id PK
        varchar nome
    }
    calendario_excecoes {
        date data PK
        varchar tipo_dia_id FK
        varchar descricao
    }
    viagens {
        varchar id PK
        varchar linha_id FK
        varchar tipo_dia_id FK
        integer partida_min
        integer capacidade
        boolean ativa
    }
    viagem_horas {
        varchar viagem_id PK, FK
        integer ordem PK, FK
        varchar linha_id FK
        integer minutos
    }
    perturbacoes {
        integer id PK
        varchar tipo
        varchar ambito
        varchar elemento_id
        text descricao
        timestamptz inicio
        timestamptz fim_previsto
        timestamptz encerrada_em
        integer atraso_min
        timestamptz criada_em
        timestamptz alterada_em
    }
    perturbacao_paragens_nao_servidas {
        integer perturbacao_id PK, FK
        varchar paragem_id PK, FK
    }
    outbox {
        uuid evento_id PK
        varchar tipo
        jsonb conteudo
        timestamptz criado_em
        timestamptz publicado_em
    }
```

A `outbox` não tem relações: guarda uma cópia do evento, e não uma referência à perturbação.

**`linhas`** — as linhas da rede (RF-01).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `id` | `VARCHAR(10)` | PK | Ex.: `L1` |
| `nome` | `VARCHAR(100)` | obrigatório | Ex.: "Estação Central - Hospital" |
| `ativa` | `BOOLEAN` | obrigatório, `TRUE` por omissão | `FALSE` tira a linha das consultas sem a apagar (A-15). Acrescentada pelo `03-linhas-ativas.sql` (#9) |

**`paragens`** — as paragens (RF-03).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `id` | `VARCHAR(10)` | PK | Ex.: `P02` |
| `nome` | `VARCHAR(100)` | obrigatório | Ex.: "Praça da República" |

**`linha_paragens`** — o percurso de cada linha, pela ordem (RF-02). Uma paragem pode estar em várias linhas (a `P02` está na L1 e na L2).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `linha_id` | `VARCHAR(10)` | PK, FK → `linhas` | Linha |
| `ordem` | `INTEGER` | PK | Posição da paragem no percurso (1, 2, 3…) |
| `paragem_id` | `VARCHAR(10)` | FK → `paragens` | Paragem nessa posição |

**`tipos_dia`** — os tipos de dia dos horários (A-07): `util`, `sabado`, `domingo_feriado`.

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `id` | `VARCHAR(20)` | PK | Identificador do tipo |
| `nome` | `VARCHAR(100)` | obrigatório | Ex.: "Dia útil" |

**`calendario_excecoes`** — datas cujo tipo de dia não é o do dia da semana, como os feriados (A-07).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `data` | `DATE` | PK | A data |
| `tipo_dia_id` | `VARCHAR(20)` | FK → `tipos_dia` | Tipo de dia nessa data |
| `descricao` | `VARCHAR(200)` | obrigatório | Ex.: "Natal" |

**`viagens`** — as viagens planeadas (A-02, A-05).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `id` | `VARCHAR(20)` | PK; `UNIQUE (id, linha_id)` | Ex.: `L1-U-0700` |
| `linha_id` | `VARCHAR(10)` | FK → `linhas` | Linha da viagem |
| `tipo_dia_id` | `VARCHAR(20)` | FK → `tipos_dia` | Tipo de dia em que circula |
| `partida_min` | `INTEGER` | `>= 0` | Partida em minutos desde o início do dia de serviço (24:30 = 1470, A-17) |
| `capacidade` | `INTEGER` | `> 0`, 80 por omissão | Lugares, para a lotação (RF-40 a RF-44, ainda não implementados) |
| `ativa` | `BOOLEAN` | `TRUE` por omissão | `FALSE` desativa a viagem sem a apagar (A-15) |

**`viagem_horas`** — a hora prevista de cada viagem em cada paragem do percurso.

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `viagem_id` | `VARCHAR(20)` | PK; FK `(viagem_id, linha_id)` → `viagens` | Viagem |
| `ordem` | `INTEGER` | PK; FK `(linha_id, ordem)` → `linha_paragens` | Posição no percurso |
| `linha_id` | `VARCHAR(10)` | obrigatório | Repetida para as duas FKs compostas |
| `minutos` | `INTEGER` | `>= 0` | Hora prevista, em minutos do dia de serviço (A-17) |

As duas FKs compostas garantem que a viagem só tem horas nas paragens da sua própria linha.

**`perturbacoes`** — as perturbações registadas pelo staff (RF-10, RF-11).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PK, identidade | Gerado pela base |
| `tipo` | `VARCHAR(20)` | `atraso`, `cancelamento`, `desvio` ou `outro` | Efeito nas viagens (RF-08) |
| `ambito` | `VARCHAR(20)` | `linha`, `paragem`, `viagem` ou `periodo` | O que é afetado |
| `elemento_id` | `VARCHAR(20)` | vazio se e só se `ambito = 'periodo'` | ID da linha, paragem ou viagem. Sem FK, porque aponta para tabelas diferentes conforme o âmbito; a existência é validada pelo Core |
| `descricao` | `TEXT` | obrigatório | Texto livre do staff |
| `inicio` | `TIMESTAMPTZ` | obrigatório | Início da vigência |
| `fim_previsto` | `TIMESTAMPTZ` | opcional, `>= inicio` | Fim previsto |
| `encerrada_em` | `TIMESTAMPTZ` | opcional | Vazio enquanto não for encerrada (RF-11) |
| `atraso_min` | `INTEGER` | `> 0`; presente se e só se `tipo = 'atraso'` | Minutos de atraso |
| `criada_em`, `alterada_em` | `TIMESTAMPTZ` | `now()` por omissão | O `alterada_em` é o `ocorrido_em` do evento (2.5) |

**`perturbacao_paragens_nao_servidas`** — as paragens que um desvio deixa de servir (A-08).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `perturbacao_id` | `INTEGER` | PK, FK → `perturbacoes` | O desvio |
| `paragem_id` | `VARCHAR(10)` | PK, FK → `paragens` | A paragem não servida |

**`outbox`** — os eventos por publicar e publicados (RF-13, RNF-04).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `evento_id` | `UUID` | PK | Igual ao `id_evento` do envelope |
| `tipo` | `VARCHAR(50)` | obrigatório | Ex.: `PerturbacaoAlterada` |
| `conteudo` | `JSONB` | obrigatório | O envelope completo (2.5) |
| `criado_em` | `TIMESTAMPTZ` | `now()` por omissão | Ordem de publicação |
| `publicado_em` | `TIMESTAMPTZ` | opcional | Vazio até o broker confirmar a publicação |

O índice parcial `outbox_por_publicar` (sobre `criado_em`, só com `publicado_em IS NULL`) serve a consulta do relay.

**Regras do modelo**

- **Nada se apaga.** As linhas e as viagens desativam-se (`ativa = FALSE`), e as perturbações encerram-se (`encerrada_em`), para não perder o histórico (A-15, RNF-13). Uma linha inativa deixa de aparecer nas consultas, e pedi-la diretamente dá 404.
- **Horas do dia de serviço.** As horas dos horários guardam-se em minutos desde o início do dia de serviço, e não como `TIME`, para aceitar viagens depois da meia-noite no mesmo dia de serviço: 24:30 = 1470 (A-17, issue #8). As horas são horas de Lisboa.
- **Restrições na base, e não só no código.** O tipo e o âmbito só aceitam os valores previstos. Os `CHECK` do `elemento_id` e do `atraso_min` estão escritos como igualdade de booleanos (`(tipo = 'atraso') = (atraso_min IS NOT NULL)`), porque um `CHECK` que dá `NULL` deixa passar a linha.
- **Scripts idempotentes.** O `02` e o `03` usam `IF NOT EXISTS` e `ON CONFLICT DO NOTHING`. O PostgreSQL só corre os scripts ao criar o volume, por isso numa base que já existe aplicam-se à mão (`deploy/dev/README.md` e `deploy/prod/README.md`, "Alterações ao esquema numa base existente").
- **Dados de exemplo.** Duas linhas (L1, L2), cinco paragens, doze viagens, quatro feriados e cinco perturbações (uma ativa de cada tipo e uma planeada), para as consultas e as demonstrações.

**Sem base de dados.** Sem `DATABASE_URL`, o Core usa os mesmos dados em memória (`services/core/app/dados.py`). É o modo dos testes unitários. Os testes de integração (#52) correm contra um PostgreSQL real, e a fixture `dois_modos` corre a mesma função nos dois modos para comparar os resultados (ver a parte 5).

### 2.2.2 Bilhetes

> Da responsabilidade do Tomás (issues #21, #24 a #29; PR #30). Aqui fica só o que já está no repositório.

Script: `deploy/dev/init-db-bilhetes/01-bilhetes.sql`.

| Tabela | O que guarda | Regras |
| --- | --- | --- |
| `tipos_bilhete` | Tipos de bilhete com nome, preço, validade, n.º de viagens e condições (RF-20, RF-21, A-01) | Preço em cêntimos inteiros. `validade_tipo` é `minutos` (com `validade_minutos`) ou `mes_civil` (sem minutos). `viagens` vazio = ilimitadas. Os tipos desativam-se (`ativo = FALSE`), não se apagam (A-15) |
| `bilhetes` | Bilhetes comprados (RF-22 a RF-26) | `codigo` único. `passageiro_id` é o `sub` da conta no Keycloak. Estados `emitido`, `ativo`, `esgotado`, `expirado`. `preco_pago_centimos` guarda o preço da compra. `UNIQUE (passageiro_id, chave_idempotencia)`: a mesma chave do mesmo passageiro não cria um segundo bilhete (RF-23) |

O script insere os quatro tipos do A-01: `SIMPLES` (150 cêntimos), `DIARIO` (450), `DEZ_VIAGENS` (1200) e `MENSAL` (4000).

### 2.2.3 Notificações

> Esqueleto criado pelo Bernardo (issue #19, PR #20). Responsável pelo resto do serviço: [a completar pelo Bernardo].

A base é criada vazia (`deploy/dev/init-db-notificacoes/01-notificacoes.sql`). As tabelas de subscrições, preferências e eventos já processados chegam na onda 2 (RF-52 a RF-54, RF-60 a RF-62).

## 2.3 Arquitetura e responsabilidades dos componentes

### 2.3.1 Componentes

| Componente | Responsabilidade | Porta em dev | Imagem |
| --- | --- | --- | --- |
| Web App (`services/web/`) | SPA React. Sem lógica de negócio: só chama as APIs | 8003 (nginx no contentor; 5173 com `npm run dev`) | `ghcr.io/fandango29/metroisjustabus-web` |
| nginx da frente (só produção) | Única porta exposta (80; 443 preparado). Encaminha `/`, `/api/<serviço>/` e `/auth/` | — | `nginxinc/nginx-unprivileged:1.30.6-alpine` |
| Core (`services/core/`) | Rede, linhas, paragens, horários, viagens, perturbações e, na onda 2, lotação. Publica os eventos das perturbações | 8000 | `ghcr.io/fandango29/metroisjustabus-core` |
| Bilhetes (`services/bilhetes/`) | Tipos de bilhete, compra, estados e validação | 8001 | `ghcr.io/fandango29/metroisjustabus-bilhetes` |
| Notificações (`services/notificacoes/`) | Subscrições, preferências e envio de notificações | 8002 | `ghcr.io/fandango29/metroisjustabus-notificacoes` |
| PostgreSQL | Uma base por serviço (`core-db`, `bilhetes-db`, `notificacoes-db`) e, em produção, a do Keycloak (`keycloak-db`) | só rede interna | `postgres:16.16` |
| RabbitMQ | Broker dos eventos entre serviços (exchange `metro.eventos`) | 5672 (só `127.0.0.1`), 15672 | `rabbitmq:4.1.8-management` |
| Keycloak | Contas, login e papéis `passageiro`, `staff` e `administrador` (realm em `deploy/dev/keycloak/`) | 8080 | `quay.io/keycloak/keycloak:26.4.7` |

Todos os serviços expõem `GET /health` (RNF-12) e `GET /version` com o SHA do commit (RNF-17).

### 2.3.2 Comunicação

```mermaid
flowchart LR
    B[Browser] -->|HTTP| N[nginx]
    N -->|/| W[Web App]
    N -->|/api/core/| C[Core]
    N -->|/api/bilhetes/| BI[Bilhetes]
    N -->|/api/notificacoes/| NO[Notificações]
    N -->|/auth/| K[Keycloak]
    C --> CDB[(core-db<br/>+ outbox)]
    BI --> BDB[(bilhetes-db)]
    NO --> NDB[(notificacoes-db)]
    K --> KDB[(keycloak-db)]
    C -.->|JWKS: chaves públicas| K
    CDB -.->|relay do outbox| R{{RabbitMQ<br/>metro.eventos}}
    R -.->|"core.perturbacao.* (onda 2)"| NO
```

Setas cheias: pedidos HTTP síncronos. Tracejadas: chaves do Keycloak e eventos.

- **Síncrono (REST) quando quem chama precisa da resposta:** o browser para a Web App e para as APIs, sempre pelo mesmo endereço do site (sem CORS, 2.6.9), e o Core para o JWKS do Keycloak, para validar os tokens (2.4.2).
- **Assíncrono (eventos) nos restantes casos:** o Core escreve o evento no outbox na mesma transação da alteração, e um relay publica-o no RabbitMQ (2.5). Quem publica não espera por quem consome, por isso as Notificações em baixo não bloqueiam o staff.
- **Nenhuma base partilhada.** Cada serviço só lê a sua base; o que outro serviço precisa chega por REST ou por evento.
- **Falhas isoladas (RNF-01).** Os upstreams do nginx de produção usam `resolve`: o nginx arranca e responde mesmo com um serviço em baixo, e só as rotas desse serviço dão erro. O Core responde e aceita escritas com o RabbitMQ em baixo (os eventos ficam no outbox), e as rotas públicas não dependem do Keycloak.

O que ainda não existe: `HorárioAlterado` e `ViagemCancelada` (Core), `BilheteEmitido` e `BilheteValidado` (Bilhetes), os consumidores das Notificações e as chamadas REST entre serviços.

### 2.3.3 Ambientes

Resumo; o detalhe está na parte 7.

| | Desenvolvimento (`deploy/dev/`) | Produção (`deploy/prod/`) |
| --- | --- | --- |
| Onde | VM `metro-dev` (runner `[self-hosted, dev]`) ou o portátil | VM `metro-prod` (runner `[self-hosted, prod]`) |
| Entrada | Cada serviço na sua porta; o nginx do contentor da Web App encaminha `/api/core/` para o Core | Só o nginx da frente; serviços, bases, RabbitMQ e Keycloak na rede interna `metro-interna` |
| Imagens | Construídas pela pipeline e descarregadas do GHCR pelo `deploy.sh` | Do GHCR pela etiqueta do SHA, nunca construídas na VM |
| Segredos | Segredos da pipeline, escritos no `.env` pelo `deploy.sh` | Segredos `PROD_*`, escritos no `.env` pelo `arrancar.sh` |
| Keycloak | `start-dev`, realm importado de `deploy/dev/keycloak/` | `start` com base própria; o mesmo realm, importado só no primeiro arranque |

Os destinos dos serviços em produção estão só em `deploy/prod/nginx/destinos.conf`, para o blue-green: trocar de versão passa a ser editar esse ficheiro e recarregar o nginx.

### 2.3.4 Pipeline de CI/CD

Resumo; o detalhe está na parte 6.

```mermaid
flowchart LR
    P[Push que altera o serviço] --> T[Lint e testes<br/>cobertura >= 70%]
    T -->|só na main| I[Imagem com a etiqueta do SHA<br/>publicada no GHCR]
    I --> D[Deploy em dev<br/>smoke test, rollback]
    D -.->|manual| PR[promover-prod.yml]
    PR --> V[Confirma run verde<br/>do SHA na main]
    V --> S[Troca a imagem, recria o contentor,<br/>smoke test pelo nginx]
    S -->|falha| RB[Rollback]
    S --> H[historico-promocoes.jsonl<br/>métricas DORA]
    RB --> H
```

- Cada serviço tem o seu workflow (`ci-cd-<serviço>.yml`), que usa o reutilizável `servico.yml`: cada componente é testado e implantado sozinho (RNF-15).
- Os testes correm no contentor da etapa `teste` do Dockerfile. No Core incluem os de integração, com um PostgreSQL e um RabbitMQ descartáveis. Abaixo de 70% de cobertura, a pipeline falha (RNF-18).
- A promoção para produção é manual (`workflow_dispatch`) e só para os três membros do grupo (`autorizar-prod.yml`). Promove um serviço de cada vez, com smoke test e rollback automático (RNF-16).

## 2.4 Interfaces (APIs REST e contratos OpenAPI)

## 2.5 Comunicação por eventos (RabbitMQ, outbox, idempotência)

## 2.6 Decisões de arquitetura e compromissos
