# 2. Design do sistema

> Responsável: Bernardo. O enunciado pede: modelos de domínio e de dados, arquitetura, responsabilidades dos componentes, interfaces, mecanismos de comunicação, e as decisões de arquitetura com os seus compromissos.

O sistema tem três serviços Python (Core, Bilhetes, Notificações) e uma Web App React, cada serviço com a sua base PostgreSQL. A Web App só chama as APIs por HTTP, através de um nginx que é a única porta exposta em produção. Entre serviços, os eventos passam pelo RabbitMQ, publicados pelo padrão outbox. A identidade e os papéis são do Keycloak. No estado final (05/12), os três serviços estão completos nas suas responsabilidades: o Core tem a consulta e a gestão da rede, dos horários e das perturbações e a lotação das viagens (RF-01 a RF-18, RF-40 a RF-42 e RF-44); o Bilhetes tem os tipos, a compra, a consulta e a validação dos bilhetes (RF-20 a RF-26 e RF-30 a RF-35); as Notificações têm as subscrições, as preferências e o envio (RF-52 a RF-54 e RF-60 a RF-62). A rastreabilidade completa está na parte 3.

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
- **Tipo de bilhete, bilhete e validação** (A-01, A-03): do serviço Bilhetes (2.2.2). Uma validação regista um bilhete numa viagem e num dia de serviço; um bilhete só gasta uma viagem por viagem (a revalidação é aceite sem gastar).
- **Lotação** (RF-40 a RF-44): a capacidade é da viagem; a ocupação de uma viagem num dia de serviço é uma estimativa, contada pelas validações (A-29). O passageiro vê só um nível (baixa, média ou alta), calculado a partir da mesma leitura que o staff usa no RF-42 (A-35).
- **Subscrição, preferências e notificação** (RF-52 a RF-54, RF-60 a RF-62): do serviço Notificações (2.2.3). Um passageiro subscreve uma linha, uma paragem ou uma viagem, escolhe os canais e os tipos de evento, e recebe no máximo uma notificação por evento e canal.

## 2.2 Modelo de dados (uma base de dados por serviço)

Cada serviço tem a sua base PostgreSQL 16 (`core-db`, `bilhetes-db`, `notificacoes-db`, e `keycloak-db` em produção), e nenhum serviço lê a base de outro. O esquema está só em `deploy/dev/init-db*/`: a produção copia estes scripts no arranque (`deploy/prod/arrancar.sh`), e os testes de integração do Core recriam o esquema com eles antes de cada teste.

### 2.2.1 Core

O Core guarda a rede, os horários, as perturbações, o outbox dos eventos e a lotação. Scripts: `deploy/dev/init-db/01-rede.sql`, `02-horarios-perturbacoes.sql`, `03-linhas-ativas.sql`, `04-paragens-ativas.sql` e `05-lotacao.sql`.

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
        boolean ativa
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
| `ativa` | `BOOLEAN` | obrigatório, `TRUE` por omissão | `FALSE` desativa a paragem sem a apagar (A-15). Acrescentada pelo `04-paragens-ativas.sql` (#91) |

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
| `capacidade` | `INTEGER` | `> 0`, 80 por omissão | Lugares, para a lotação (RF-40; a ocupação é a de `ocupacao_viagens`, RF-41 a RF-44; o nível do RF-43 sai desta capacidade e da ocupação, A-35) |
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

**`ocupacao_viagens`** — a ocupação estimada de cada viagem num dia de serviço (RF-41, RF-44; `05-lotacao.sql`).

| Coluna | Tipo | Restrições | Significado |
| --- | --- | --- | --- |
| `viagem_id` | `VARCHAR(20)` | PK, FK → `viagens` | A viagem |
| `data_servico` | `DATE` | PK | O dia de serviço (A-17) |
| `ocupacao` | `INTEGER` | `>= 0`, 0 por omissão | Soma 1 por cada `BilheteValidado` novo |

**`eventos_processados`** — os eventos já tratados pelo consumidor da lotação, para uma entrega repetida não contar duas vezes (RF-44): `id_evento` (`UUID`, PK) e `recebido_em` (`TIMESTAMPTZ`, `now()` por omissão).

**Regras do modelo**

- **Nada se apaga.** As linhas e as viagens desativam-se (`ativa = FALSE`), e as perturbações encerram-se (`encerrada_em`), para não perder o histórico (A-15, RNF-13). Uma linha inativa deixa de aparecer nas consultas, e pedi-la diretamente dá 404.
- **Horas do dia de serviço.** As horas dos horários guardam-se em minutos desde o início do dia de serviço, e não como `TIME`, para aceitar viagens depois da meia-noite no mesmo dia de serviço: 24:30 = 1470 (A-17, issue #8). As horas são horas de Lisboa.
- **Restrições na base, e não só no código.** O tipo e o âmbito só aceitam os valores previstos. Os `CHECK` do `elemento_id` e do `atraso_min` estão escritos como igualdade de booleanos (`(tipo = 'atraso') = (atraso_min IS NOT NULL)`), porque um `CHECK` que dá `NULL` deixa passar a linha.
- **Scripts idempotentes.** O `02` e o `03` usam `IF NOT EXISTS` e `ON CONFLICT DO NOTHING`. O PostgreSQL só corre os scripts ao criar o volume, por isso numa base que já existe aplicam-se à mão (`deploy/dev/README.md` e `deploy/prod/README.md`, "Alterações ao esquema numa base existente").
- **Dados de exemplo.** Duas linhas (L1, L2), cinco paragens, doze viagens, quatro feriados e cinco perturbações (uma ativa de cada tipo e uma planeada), para as consultas e as demonstrações.

**Sem base de dados.** Sem `DATABASE_URL`, o Core usa os mesmos dados em memória (`services/core/app/dados.py`). É o modo dos testes unitários. Os testes de integração (#52) correm contra um PostgreSQL real, e a fixture `dois_modos` corre a mesma função nos dois modos para comparar os resultados (ver a parte 5).

### 2.2.2 Bilhetes

> Da responsabilidade do Tomás (issues #21, #24 a #29; PR #30) e, na validação, da #86.

Scripts em `deploy/dev/init-db-bilhetes/`: `01-bilhetes.sql` (tipos e bilhetes), `02-tipos-ilimitados-so-passes.sql` (a regra das viagens ilimitadas nos passes), `03-primeira-validacao.sql` (`primeira_validacao_em`), `04-outbox.sql` e `05-validacoes.sql`.

| Tabela | O que guarda | Regras |
| --- | --- | --- |
| `tipos_bilhete` | Tipos de bilhete com nome, preço, validade, n.º de viagens e condições (RF-20, RF-21, A-01) | Preço em cêntimos inteiros. `validade_tipo` é `minutos` (com `validade_minutos`) ou `mes_civil` (sem minutos). `viagens` vazio = ilimitadas. Os tipos desativam-se (`ativo = FALSE`), não se apagam (A-15) |
| `bilhetes` | Bilhetes comprados (RF-22 a RF-26) | `codigo` único. `passageiro_id` é o `sub` da conta no Keycloak. Estados `emitido`, `ativo`, `esgotado`, `expirado`. `preco_pago_centimos` guarda o preço da compra. `UNIQUE (passageiro_id, chave_idempotencia)`: a mesma chave do mesmo passageiro não cria um segundo bilhete (RF-23). `primeira_validacao_em` (03) fica vazio até à primeira validação (RF-34). O estado que a API devolve é calculado (RF-25), não lido da coluna `estado` |
| `outbox` | Os eventos `BilheteEmitido` e `BilheteValidado` por publicar e publicados (RNF-04) | Igual à do Core: `evento_id` PK, `tipo`, `conteudo` JSONB, `criado_em`, `publicado_em` (04) |
| `validacoes` | As validações aceites de bilhetes numa viagem (RF-30 a RF-35; 05) | FK para `bilhetes` e `tipos_bilhete`. `linha_id`, `viagem_id`, `data_servico` e `paragem_id` guardam-se como chegam, sem consultar o Core (RNF-01). `consumiu_viagem` diz se gastou uma viagem. `UNIQUE (validador_id, chave_idempotencia)` (um pedido repetido não valida duas vezes) e `UNIQUE (bilhete_id, viagem_id, data_servico)` (um bilhete só tem uma validação por viagem e dia). Índices por linha, por viagem e por instante, para a consulta do staff (RF-35) |

O script insere os quatro tipos do A-01: `SIMPLES` (150 cêntimos), `DIARIO` (450), `DEZ_VIAGENS` (1200) e `MENSAL` (4000).

### 2.2.3 Notificações

> Do Bernardo (issues #19, #92 e #96).

Scripts em `deploy/dev/init-db-notificacoes/`: `01-notificacoes.sql` (só comentários, nada a criar), `02-subscricoes.sql` e `03-notificacoes-enviadas.sql`.

| Tabela | O que guarda | Regras |
| --- | --- | --- |
| `subscricoes` | As subscrições de cada passageiro (RF-52, RF-53) | `tipo` é `linha`, `paragem` ou `viagem`; `alvo_id` só com o formato dos IDs (o Core não é consultado, RNF-01). `passageiro_id` é o `sub` do token. `UNIQUE (passageiro_id, tipo, alvo_id)`: subscrever duas vezes devolve a existente. `ativa` passa a falso quando a linha ou a paragem é desativada (A-15) |
| `preferencias` | Os canais e os tipos de evento de cada passageiro (RF-54) | `passageiro_id` PK. `canais` só `app` e `email`; `tipos_evento` só `perturbacao`, `horario` e `rede`; nenhuma lista pode ficar vazia |
| `notificacoes` | As notificações enviadas (RF-60 a RF-62) | `canal` `app` ou `email`; `estado` `entregue` (caixa de entrada) ou `simulado` (email, sem endereços); texto de 1 a 200 caracteres. `UNIQUE (passageiro_id, id_evento, canal)`: uma só notificação por passageiro, evento e canal (RF-62). Índice `notificacoes_caixa` para a caixa de entrada |

Nas Notificações não há tabela de eventos processados: a deduplicação do consumidor é o `UNIQUE` de `notificacoes`, com `ON CONFLICT DO NOTHING` (2.5.4). O Core, que conta ocupação e por isso precisa de uma por evento, tem a `eventos_processados` (2.2.1).

## 2.3 Arquitetura e responsabilidades dos componentes

### 2.3.1 Componentes

| Componente | Responsabilidade | Porta em dev | Imagem |
| --- | --- | --- | --- |
| Web App (`services/web/`) | SPA React. Sem lógica de negócio: só chama as APIs | 8003 (nginx no contentor; 5173 com `npm run dev`) | `ghcr.io/fandango29/metroisjustabus-web` |
| nginx da frente (só produção) | Única porta exposta: HTTPS na 443 (certificado de uma autoridade própria, o plano B da 7.6.1) e a 80 a redirecionar para HTTPS. Encaminha `/`, `/api/<serviço>/` e `/auth/` | — | `nginxinc/nginx-unprivileged:1.30.6-alpine` |
| Core (`services/core/`) | Rede, linhas, paragens, horários, viagens, perturbações e lotação. Publica os eventos das perturbações, dos horários e da rede e consome as validações para a lotação | 8000 | `ghcr.io/fandango29/metroisjustabus-core` |
| Bilhetes (`services/bilhetes/`) | Tipos de bilhete, compra, estados e validação. Publica os eventos dos bilhetes emitidos e validados | 8001 | `ghcr.io/fandango29/metroisjustabus-bilhetes` |
| Notificações (`services/notificacoes/`) | Subscrições, preferências e envio de notificações; consome os eventos do Core | 8002 | `ghcr.io/fandango29/metroisjustabus-notificacoes` |
| PostgreSQL | Uma base por serviço (`core-db`, `bilhetes-db`, `notificacoes-db`) e, em produção, a do Keycloak (`keycloak-db`) | só rede interna | `postgres:16.16` |
| RabbitMQ | Broker dos eventos entre serviços (exchange `metro.eventos`) | 5672 (só `127.0.0.1`), 15672 | `rabbitmq:4.1.8-management` |
| Keycloak | Contas, login e papéis `passageiro`, `staff`, `administrador` e `validador` (este só no cliente `validador`; realm em `deploy/dev/keycloak/`) | 8080 | `quay.io/keycloak/keycloak:26.4.7` |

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
    BI --> BDB[(bilhetes-db<br/>+ outbox)]
    NO --> NDB[(notificacoes-db)]
    K --> KDB[(keycloak-db)]
    C -.->|JWKS: chaves públicas| K
    BI -.->|JWKS| K
    NO -.->|JWKS| K
    CDB -.->|relay do outbox| R{{RabbitMQ<br/>metro.eventos}}
    BDB -.->|relay do outbox| R
    R -.->|"core.perturbacao.alterada<br/>core.horario.alterado<br/>core.rede.alterada"| NO
    R -.->|"bilhetes.bilhete.validado"| C
    NO -->|"GET públicos (linhas de uma paragem, viagens de uma linha)"| C
```

Setas cheias: pedidos HTTP síncronos. Tracejadas: chaves do Keycloak e eventos.

- **Síncrono (REST) quando quem chama precisa da resposta:** o browser para a Web App e para as APIs, sempre pelo mesmo endereço do site (sem CORS, 2.6.9), e cada serviço para o JWKS do Keycloak, para validar os tokens (2.4.2). As Notificações também pedem ao Core, por REST (`CORE_URL`), as linhas de uma paragem e as viagens de uma linha, para saberem quem é afetado por um evento.
- **Assíncrono (eventos) nos restantes casos:** o Core e o Bilhetes escrevem o evento no outbox na mesma transação da alteração, e um relay de cada serviço publica-o no RabbitMQ (2.5). Quem publica não espera por quem consome, por isso as Notificações em baixo não bloqueiam o staff nem a compra de bilhetes.
- **Nenhuma base partilhada.** Cada serviço só lê a sua base; o que outro serviço precisa chega por REST ou por evento.
- **Falhas isoladas (RNF-01).** Os upstreams do nginx de produção usam `resolve`: o nginx arranca e responde mesmo com um serviço em baixo, e só as rotas desse serviço dão erro. O Core responde e aceita escritas com o RabbitMQ em baixo (os eventos ficam no outbox), e as rotas públicas não dependem do Keycloak.

Eventos publicados: `PerturbacaoAlterada` (`core.perturbacao.alterada`), `HorarioAlterado` (`core.horario.alterado`) e `RedeAlterada` (`core.rede.alterada`) pelo Core; `BilheteEmitido` (`bilhetes.bilhete.emitido`) e `BilheteValidado` (`bilhetes.bilhete.validado`) pelo Bilhetes. Consumidores: o Core, na fila `core.lotacao` (só o `BilheteValidado`, para a lotação), e as Notificações, na fila `notificacoes.eventos` (os três do Core). Ninguém consome o `BilheteEmitido`. Detalhes na 2.5.

### 2.3.3 Ambientes

Resumo; o detalhe está na parte 7.

| | Desenvolvimento (`deploy/dev/`) | Produção (`deploy/prod/`) |
| --- | --- | --- |
| Onde | VM `metro-dev` (runner `[self-hosted, dev]`) ou o portátil | VM `metro-prod` (runner `[self-hosted, prod]`) |
| Entrada | Cada serviço na sua porta; o nginx do contentor da Web App encaminha `/api/core/` para o Core | Só o nginx da frente; serviços, bases, RabbitMQ e Keycloak na rede interna `metro-interna` |
| Imagens | Construídas pela pipeline e descarregadas do GHCR pelo `deploy.sh` | Do GHCR pela etiqueta do SHA, nunca construídas na VM |
| Segredos | Segredos da pipeline, escritos no `.env` pelo `deploy.sh` | Segredos `PROD_*`, escritos no `.env` pelo `arrancar.sh` |
| Keycloak | `start-dev`, realm importado de `deploy/dev/keycloak/` | `start` com base própria; o mesmo realm, importado só no primeiro arranque |

Os destinos dos serviços em produção estão só no `cores/ativas.conf`, incluído pelo `deploy/prod/nginx/destinos-bluegreen.conf` (o `destinos.conf` da pasta fixa) e gerado pelo `bluegreen.sh`: trocar de versão é gerar esse ficheiro e recarregar o nginx.

### 2.3.4 Pipeline de CI/CD

Resumo; o detalhe está na parte 6.

```mermaid
flowchart LR
    P[Push que altera o serviço] --> T[Lint e testes<br/>cobertura >= 70%]
    T -->|só na main| I[Imagem com a etiqueta do SHA<br/>publicada no GHCR]
    I --> D[Deploy em dev<br/>smoke test, rollback]
    D -.->|manual| PR[promover-prod.yml]
    PR --> V[Confirma run verde<br/>do SHA na main]
    V --> M[Migrações do SHA<br/>core e bilhetes]
    M --> N[Arranca a cor inativa<br/>blue ou green]
    N --> VI[Verifica a cor nova<br/>pela rede interna]
    VI --> S[Troca no nginx<br/>nginx -t e reload]
    S --> O[Observa pela frente]
    O -->|falha| RB[Rollback automático<br/>para a cor anterior]
    O --> H[historico-promocoes.jsonl<br/>métricas DORA]
    RB --> H
```

- Cada serviço tem o seu workflow (`ci-cd-<serviço>.yml`), que usa o reutilizável `servico.yml`: cada componente é testado e implantado sozinho (RNF-15).
- Os testes correm no contentor da etapa `teste` do Dockerfile. No Core e no Bilhetes incluem os de integração, com um PostgreSQL e um RabbitMQ descartáveis. Abaixo de 70% de cobertura, a pipeline falha (RNF-18).
- A promoção para produção é manual (`workflow_dispatch`) e só para os três membros do grupo (`autorizar-prod.yml`). Promove um serviço de cada vez em blue-green (RNF-16): cada serviço tem duas cores, a nova é verificada pela rede interna antes de receber tráfego, a troca é um `nginx -t` seguido de reload, e uma falha na observação faz rollback automático para a cor anterior. O rollback também se pode pedir à mão (`rollback-prod.yml`). A estratégia e a configuração estão em 7.2 e 7.3.

## 2.4 Interfaces (APIs REST e contratos OpenAPI)

Em produção, cada API está em `/api/<serviço>/` e o nginx tira o prefixo: `/api/core/linhas` chega ao Core como `/linhas`. Os erros vêm em JSON (`{"detail": "..."}`), e um valor inválido recebido nunca é repetido na mensagem. Cada endpoint tem um docstring que começa pelo ID do requisito.

O FastAPI gera o contrato OpenAPI de cada serviço a partir do código. Até hoje, o contrato não está exportado nem versionado no repositório: obtém-se em `/openapi.json` de cada serviço. Exportá-lo e versioná-lo na pipeline fica como trabalho futuro (RNF-14).

### 2.4.1 Endpoints do Core

Fonte: `services/core/app/main.py`.

| Método | Caminho | Acesso | Requisito | Sucesso | Erros |
| --- | --- | --- | --- | --- | --- |
| GET | `/health` | público | RNF-12 | 200 `{"status": "ok"}` | — |
| GET | `/version` | público | RNF-17 | 200 com o SHA do commit | — |
| GET | `/linhas?q=` | público | RF-01, RF-07 | 200, lista das linhas (com `q`, só as que o têm no nome, sem distinguir acentos nem maiúsculas) | 422 `q` vazio ou com mais de 60 caracteres |
| GET | `/paragens?q=` | público | RF-07 | 200, as paragens ativas `{id, nome}` (com `q`, só as que o têm no nome) | 422 `q` inválido |
| GET | `/linhas/{linha_id}/paragens` | público | RF-02 | 200, paragens pela ordem do percurso | 404 linha não encontrada |
| GET | `/paragens/{paragem_id}` | público | RF-03 | 200, paragem e linhas ativas que a servem | 404 paragem não encontrada |
| GET | `/linhas/{linha_id}/horario?data=` | público | RF-04, RF-08 | 200, tipo de dia e viagens, cada uma com o estado | 404 linha inexistente ou inativa; 422 data fora de `AAAA-MM-DD` |
| GET | `/paragens/{paragem_id}/proximas-passagens?limite=&a_partir_de=` | público | RF-05, RF-08 | 200, até `limite` passagens (5 por omissão, 20 no máximo), cada uma com `data_servico`; lista vazia se não houver mais nesse dia | 404 paragem não encontrada; 422 limite ou data e hora inválidos |
| GET | `/viagens/{viagem_id}?data=` | público | RF-06, RF-08 | 200, linha, partida, passagens e estado | 404 viagem inexistente ou inativa, ou que não circula nessa data (diz o tipo de dia em que circula); 422 data inválida |
| GET | `/perturbacoes?linha=&paragem=` | público | RF-12 | 200, perturbações ativas e planeadas, sem os campos internos | 422 ID com formato inválido |
| POST | `/perturbacoes` | staff | RF-10, RF-13 | 201, perturbação criada com o `id` | 401, 403, 503; 422 dados inválidos |
| PATCH | `/perturbacoes/{id}` | staff | RF-11, RF-13 | 200, perturbação alterada (só os campos enviados; `null` limpa um campo opcional) | 401, 403, 503; 404 inexistente; 409 encerrada; 422 dados inválidos |
| POST | `/perturbacoes/{id}/encerrar` | staff | RF-11, RF-13 | 200, perturbação encerrada; repetir não dá erro nem muda a data (RNF-03) | 401, 403, 503; 404 inexistente |
| GET | `/gestao/perturbacoes/historico?linha_id=&limite=&pagina=` | staff | RF-14 | 200, `{itens, pagina, limite, tem_seguinte}`: as perturbações passadas, das mais recentes para as mais antigas | 401, 403, 503; 422 filtro inválido |
| POST | `/paragens` | staff | RF-15 | 201, paragem `{id, nome, ativa}` | 401, 403, 503; 409 ID repetido; 422 dados inválidos |
| PATCH | `/paragens/{id}` | staff | RF-15 | 200, paragem com o nome novo | 401, 403, 503; 404; 422 |
| POST | `/paragens/{id}/desativar` | staff | RF-15 | 200; desativar de novo não dá erro | 401, 403, 503; 404; 409 há linhas ativas que a servem |
| GET | `/gestao/paragens` | staff | RF-15 | 200, todas as paragens, ativas e inativas | 401, 403, 503 |
| POST | `/linhas` | staff | RF-16 | 201, linha com a sequência de paragens | 401, 403, 503; 409 ID repetido; 422 |
| PATCH | `/linhas/{id}` | staff | RF-16 | 200, linha com o nome novo | 401, 403, 503; 404; 422 |
| POST | `/linhas/{id}/desativar` | staff | RF-16 | 200; desativar de novo não dá erro | 401, 403, 503; 404 |
| PUT | `/linhas/{id}/paragens` | staff | RF-16 | 200, a sequência substituída numa transação | 401, 403, 503; 404; 409 a linha já tem viagens; 422 |
| POST | `/tipos-dia` | staff | RF-17 | 201, tipo de dia criado | 401, 403, 503; 409; 422 |
| PATCH | `/tipos-dia/{id}` | staff | RF-17 | 200, tipo de dia com o nome novo | 401, 403, 503; 404; 422 |
| PUT | `/calendario-excecoes/{data}` | staff | RF-17 | 200, exceção criada ou substituída (A-07) | 401, 403, 503; 422 |
| GET | `/gestao/tipos-dia` | staff | RF-17 | 200, os tipos de dia e as exceções | 401, 403, 503 |
| POST | `/viagens` | staff | RF-17, RF-40 | 201, viagem com as horas e a capacidade | 401, 403, 503; 409; 422 |
| PATCH | `/viagens/{id}` | staff | RF-17, RF-40 | 200, viagem com o tipo de dia, as horas ou a capacidade novos | 401, 403, 503; 404; 409 viagem desativada; 422 |
| POST | `/viagens/{id}/desativar` | staff | RF-17 | 200; desativar de novo não dá erro | 401, 403, 503; 404 |
| GET | `/gestao/viagens?linha_id=` | staff | RF-17, RF-40 | 200, todas as viagens da linha, ativas e inativas | 401, 403, 503; 404 linha inexistente; 422 sem `linha_id` |
| GET | `/viagens/{id}/ocupacao?data=` | staff | RF-42 | 200, `capacidade`, `ocupacao`, `disponivel` e `percentagem` (estimativa, pode passar de 100) | 401, 403, 503; 404 viagem inexistente; 422 data inválida |
| GET | `/viagens/{id}/lotacao?data=` | público | RF-43 | 200, `{viagem, data, nivel}` com `nivel` `baixa`, `media` ou `alta` (A-35); nunca a ocupação nem a capacidade | 404 viagem inexistente; 422 data inválida; 503 base indisponível |

Os 401, 403 e 503 vêm da dependência do papel `staff` (2.4.2). Os 404, 409 e 422 são os das exceções que o `main.py` mapeia (`RecursoNaoEncontrado`, `Conflito` e `DadosInvalidos`) e que o repositório levanta em cada rota; um ID fora do formato no caminho também dá 404. Cada escrita que muda alguma coisa gera o evento da 2.5. Sem `data`, as consultas usam o dia de hoje em Lisboa (A-17). Os estados das viagens são `normal`, `atrasada`, `cancelada` e `desviada` (RF-08); as passagens trazem `servida: false` nas paragens não servidas de um desvio.

O registo (RF-10) recusa com 422: tipo ou âmbito fora dos valores, elemento do âmbito inexistente (exceto `periodo`), fim previsto que não é depois do início, `atraso_minutos` fora de um atraso ou em falta num atraso, e paragens não servidas fora de um desvio ou fora do âmbito.

### 2.4.2 Autenticação e autorização (RNF-09)

Fonte: `services/core/app/autenticacao.py`.

- **Token.** JWT emitido pelo Keycloak, no cabeçalho `Authorization: Bearer`. Cada rota protegida declara o papel numa dependência (`exigir_papel("staff")`). As rotas públicas não dependem do Keycloak.
- **Assinatura.** Só RS256, com a chave do JWKS do realm escolhida pelo `kid`. `alg: none` e HS* são recusados antes de se irem buscar chaves. As chaves ficam em cache 10 minutos; um `kid` desconhecido renova o JWKS, no máximo uma vez a cada 30 s.
- **Claims.** `exp`, `iat` e `nbf` (30 s de tolerância), `iss` (o URL público do realm), `typ: "Bearer"` (recusa ID tokens) e `azp` (o cliente `web` ou o cliente `validador`). Os papéis vêm de `realm_access.roles`, e cada cliente só traz os seus: no `validador` só conta o papel `validador`; no `web` conta tudo menos esse. O `aud` não é validado (2.6.11).
- **Respostas.** Sem token ou com token inválido: 401, sempre com a mesma mensagem, sem dizer o motivo. Sem o papel: 403. Sem configuração ou sem chaves: 503, ou seja, falha fechada.
- **Registos.** Nunca se regista o token nem os cabeçalhos; uma recusa regista só a classe do erro. Cada escrita do staff deixa uma linha de auditoria com o `sub`, a ação e o ID da perturbação (com o `correlation_id` do pedido).
- **Configuração.** `KEYCLOAK_ISSUER` (URL público do realm), `KEYCLOAK_JWKS_URL` (URL interno das chaves) `KEYCLOAK_CLIENTE` (`web` por omissão) e `KEYCLOAK_CLIENTE_VALIDADOR` (`validador` por omissão). Só URLs e nomes, nenhum segredo.

### 2.4.3 Bilhetes e Notificações

Fonte: `services/bilhetes/app/main.py` e `services/notificacoes/app/main.py`. Os dois validam o token como o Core (2.4.2). O `validador` é o papel das máquinas de validação, só no cliente `validador` do Keycloak (um token da Web App nunca valida).

| Serviço | Método | Caminho | Acesso | Requisito |
| --- | --- | --- | --- | --- |
| Bilhetes | GET | `/health`, `/version` | público | RNF-12, RNF-17 |
| Bilhetes | GET | `/tipos-bilhete` | público | RF-20 (os tipos ativos) |
| Bilhetes | POST | `/tipos-bilhete` | staff | RF-21 |
| Bilhetes | PATCH | `/tipos-bilhete/{tipo_id}` | staff | RF-21 |
| Bilhetes | POST | `/tipos-bilhete/{tipo_id}/desativar` | staff | RF-21 |
| Bilhetes | POST | `/bilhetes` (cabeçalho `Idempotency-Key`) | passageiro | RF-22, RF-23 |
| Bilhetes | GET | `/bilhetes/meus` | passageiro | RF-24 |
| Bilhetes | GET | `/bilhetes/{bilhete_id}` | passageiro | RF-24 a RF-26 |
| Bilhetes | POST | `/validacoes` (cabeçalho `Idempotency-Key`) | validador | RF-30 a RF-34 |
| Bilhetes | GET | `/validacoes` | staff | RF-35 |
| Notificações | GET | `/health`, `/version` | público | RNF-12, RNF-17 |
| Notificações | POST | `/subscricoes` | passageiro | RF-52 |
| Notificações | GET | `/subscricoes` | passageiro | RF-53 |
| Notificações | DELETE | `/subscricoes/{subscricao_id}` | passageiro | RF-53 |
| Notificações | GET | `/preferencias` | passageiro | RF-54 |
| Notificações | PUT | `/preferencias` | passageiro | RF-54 |
| Notificações | GET | `/notificacoes` | passageiro | RF-61 |

O bilhete e as subscrições são sempre os do `sub` do token: o bilhete de outro passageiro dá 404, igual ao inexistente.

## 2.5 Comunicação por eventos (RabbitMQ, outbox, idempotência)

Todos os eventos seguem `docs/convencao-eventos.md`, acordada pelo grupo (#42). Há cinco eventos publicados, todos com o mesmo mecanismo: no Core, o `PerturbacaoAlterada` (RF-13, #16), o `HorarioAlterado` e o `RedeAlterada` (RF-15 a RF-18, #91); no Bilhetes, o `BilheteEmitido` (RF-22, #59) e o `BilheteValidado` (RF-34, #86). Há dois consumidores (2.5.4). Não existe nenhum evento `ViagemCancelada`: o cancelamento de uma viagem é uma perturbação do tipo `cancelamento`, e chega no `PerturbacaoAlterada`.

### 2.5.1 O evento `PerturbacaoAlterada`

| Campo | Valor |
| --- | --- |
| Exchange | `metro.eventos`, topic, durável |
| Routing key | `core.perturbacao.alterada` (formato `<serviço>.<entidade>.<ação>`), para as três ações; a ação vai em `dados.acao` |
| Quando | Em cada escrita de uma perturbação: `registada`, `alterada`, `encerrada`. Encerrar uma perturbação já encerrada não gera evento |
| Mensagem | Persistente, `content_type: application/json`; propriedades AMQP `message_id` = `id_evento`, `correlation_id`, `type` = `tipo` |

Envelope (igual em todos os eventos; fonte: `app/envelope.py`, igual no Core e no Bilhetes, e os dados em `services/core/app/eventos.py`):

| Campo | Conteúdo |
| --- | --- |
| `id_evento` | uuid4; é também o `evento_id` da linha do outbox |
| `tipo` | `PerturbacaoAlterada` |
| `versao` | `1` |
| `ocorrido_em` | O `alterada_em` da perturbação, em UTC com `Z` |
| `origem` | `core` |
| `correlation_id` | O `X-Correlation-ID` do pedido do staff; fora de um pedido, um uuid4 novo (RNF-12) |
| `dados` | `perturbacao_id`, `acao`, `tipo`, `ambito`, `elemento_id`, `descricao`, `inicio`, `fim_previsto`, `encerrada_em`, `atraso_minutos`, `paragens_nao_servidas` (ordenadas) |

**Versões.** Acrescentar campos não muda a versão; remover um campo ou mudar o seu significado aumenta a `versao`.

**Os outros dois eventos do Core** têm o mesmo envelope (`origem` `core`, fonte `services/core/app/eventos.py`) e são escritos no outbox na transação de cada escrita do staff que muda alguma coisa:

| Evento | Routing key | `dados` (lista fixa) | Quando |
| --- | --- | --- | --- |
| `HorarioAlterado` | `core.horario.alterado` | `acao`, `viagem_id`, `linha_id`, `tipo_dia_id`, `data`, `campos` (os que não se aplicam à ação vão a `null`) | Ações `viagem_criada`, `viagem_alterada`, `viagem_desativada`, `tipo_dia_criado`, `tipo_dia_alterado` e `excecao_definida` |
| `RedeAlterada` | `core.rede.alterada` | `acao`, `paragem_id`, `linha_id`, `campos` | Ações `paragem_criada`, `paragem_alterada`, `paragem_desativada`, `linha_criada`, `linha_alterada`, `linha_desativada` e `sequencia_alterada` |

As escritas que não mudam nada não geram evento, e os eventos nunca levam nomes, horas nem o `sub` do staff.

### 2.5.2 O evento `BilheteEmitido`

| Campo | Valor |
| --- | --- |
| Routing key | `bilhetes.bilhete.emitido`, na exchange `metro.eventos` |
| Quando | Em cada compra nova (`repositorio._depois_de_emitir`), na transação da compra. Uma compra repetida com a mesma chave (RF-23), a chave reutilizada, o pagamento recusado e o tipo inexistente ou desativado não geram evento |
| Envelope | O da 2.5.1, com `tipo` `BilheteEmitido`, `origem` `bilhetes` e `ocorrido_em` = `comprado_em` do bilhete; fonte: `services/bilhetes/app/eventos.py` |
| `dados` | `bilhete_id`, `tipo_bilhete_id`, `preco_pago_centimos` |

Os dados são os mínimos (RNF-11, A-19): nunca o código do bilhete, que é a credencial lida no QR (RF-26), nem a chave de idempotência, nem o `passageiro_id`. Com o `passageiro_id`, cada consumidor guardaria um identificador pessoal e teria de o apagar no RF-55. Se um consumidor vier a precisar dele, acrescenta-se o campo sem mudar a versão. Nenhum consumidor atual o consome.

**`BilheteValidado`** (RF-34, `repositorio._depois_de_validar`): routing key `bilhetes.bilhete.validado`, `origem` `bilhetes`, escrito no outbox na transação de cada validação aceite nova (a revalidação e as recusadas não geram evento). O `ocorrido_em` é o instante da validação. `dados`: `validacao_id`, `tipo_bilhete_id`, `linha_id`, `viagem_id`, `data_servico`, `paragem_id` e `validado_em`. Também sem o `validador_id` e sem o `bilhete_id`: juntá-lo às viagens seguia as deslocações de uma pessoa (A-19). É consumido pelo Core para a lotação.

### 2.5.3 Outbox e relay

```mermaid
sequenceDiagram
    participant S as Staff (Web App)
    participant C as Core (pedido)
    participant DB as core-db
    participant R as Relay (thread do Core)
    participant MQ as RabbitMQ
    S->>C: POST/PATCH /perturbacoes
    C->>DB: BEGIN, escreve a perturbação
    C->>DB: INSERT INTO outbox (mesma transação)
    C->>DB: COMMIT
    C-->>S: 201 / 200
    loop em cada passo
        R->>DB: reserva até 100 linhas por publicar (FOR UPDATE SKIP LOCKED)
        R->>MQ: publica em metro.eventos (publisher confirms)
        MQ-->>R: confirma
        R->>DB: marca publicado_em só nas confirmadas
    end
```

- **Escrita** (`repositorio._depois_de_escrever`): o evento entra no outbox na mesma transação da perturbação. Se a transação falhar, não fica nem a perturbação nem o evento. Em memória, vai para `dados.OUTBOX`.
- **Relay** (`app/relay.py`, o mesmo ficheiro no Core e no Bilhetes, verificado pelo `scripts/verificar-copias.sh`): uma thread de cada serviço que arranca no `lifespan`. No Bilhetes, a escrita é a da compra (2.5.2), e o diagrama é igual, com a compra no lugar da perturbação. Publica com publisher confirms e marca só as linhas confirmadas. Não declara filas (cada consumidor declara a sua) e publica sem `mandatory` (2.6.8).
- **Falhas (RNF-01, RNF-04).** Sem `DATABASE_URL` o relay não arranca; sem `RABBITMQ_URL` avisa e não arranca. Com o broker ou a base em baixo, o Core continua a responder e a aceitar escritas, e os eventos esperam no outbox. O relay tenta de novo com uma espera crescente (1, 2, 4… até 60 s, mais até 20% ao acaso) e volta a 1 s depois de um sucesso. O `/health` não depende do broker.
- **Registos.** Só a classe do erro, a tentativa e a espera; nunca o URL nem o texto do erro. O logger do `pika` fica em CRITICAL, porque regista os parâmetros da ligação.

### 2.5.4 Garantias para os consumidores

- **Pelo menos uma vez.** Se o commit que marca a linha falhar depois da confirmação do broker, a linha volta a ser publicada (`relay.py`). Os consumidores têm de ser idempotentes pelo `id_evento`: o Core com a tabela de eventos já processados, as Notificações com o `UNIQUE` das notificações (ver as filas abaixo).
- **Ordem.** Não é garantida entre perturbações diferentes. Para a mesma perturbação, o consumidor usa o `ocorrido_em` para descartar versões antigas.
- **Filas.** Cada consumidor declara a sua fila durável e liga-a às routing keys que lhe interessam, com prefetch 10 e confirmação (ack) só depois do commit. Não há dead-letter queue: uma mensagem malformada ou de versão desconhecida regista um aviso (sem o corpo) e é confirmada.
  - `core.lotacao` (Core, `app/lotacao.py`): ligada a `bilhetes.bilhete.validado`. A deduplicação é a tabela `eventos_processados`: o `id_evento` regista-se na mesma transação que soma 1 a `ocupacao_viagens`, e um evento repetido não muda nada. Uma viagem desconhecida regista um aviso, não muda a ocupação e o evento fica processado.
  - `notificacoes.eventos` (Notificações, `app/consumidor.py`): ligada a `core.perturbacao.alterada`, `core.horario.alterado` e `core.rede.alterada`. A deduplicação é o `UNIQUE (passageiro_id, id_evento, canal)` de `notificacoes`, com `ON CONFLICT DO NOTHING`: o canal só é chamado nas notificações novas. Se o Core não responder ao pedir os afetados, a mensagem não é confirmada e volta.
  - Os eventos de antes de a fila existir não lhe chegam (2.6.8).

## 2.6 Decisões de arquitetura e compromissos

As decisões e os pressupostos tomados durante a implementação, cada um com a razão e a fonte. As issues e os pull requests citados não têm comentários: as razões vêm das suas descrições, dos docstrings e do `CLAUDE.md`. Onde há uma limitação que resulta da própria decisão, fica no fim.

### 2.6.1 Dia de serviço e viagens depois da meia-noite (A-17)

**Decisão.** As horas dos horários são minutos desde o início do dia de serviço, e as viagens depois da meia-noite pertencem ao dia de serviço anterior, com horas acima de 24:00 (24:30 = 1470; até 48:00). A viagem das 24:30 de sexta consulta-se com a data de sexta, e com a de sábado dá 404. As horas são de Lisboa.

**Porquê.** Para "aceitar viagens depois da meia-noite no mesmo dia de serviço, por exemplo 24:30 (A-17): minutos desde o início do dia de serviço ou `INTERVAL`, não `TIME`" (issue #8). As viagens da noite aparecem "no dia de serviço anterior […] e não no dia civil seguinte" (PR #46), e as próximas passagens juntam "o fim do dia de serviço anterior com o dia atual" (issue #11).

**Consequências.** Cada consulta converte as horas do dia de serviço em instantes de Lisboa (`repositorio.py`), as passagens trazem a `data_servico` (2.6.10) e a Web App mostra as horas depois da meia-noite como "00:30 (+1)" (`services/web/src/componentes/Hora.jsx`).

### 2.6.2 O âmbito `periodo` é a rede inteira (A-23)

**Decisão.** Uma perturbação de âmbito `periodo` não tem `elemento_id` e afeta todas as linhas, paragens e viagens durante a sua vigência. Qualquer âmbito afeta a viagem inteira.

**Porquê.** O âmbito `periodo` foi "interpretado como "toda a rede durante esse período" (a greve de exemplo). A confirmar no grupo, e a registar como pressuposto novo na parte 1 do relatório" (PR #18). O PR #49 chama-lhe A-23.

**Estado.** O pressuposto foi seguido em toda a implementação (RF-08 e RF-12). Ainda só aparece no PR #49: a especificação da M1 e a parte 1 têm 22 pressupostos (A-01 a A-22), por isso foi registado como A-23 na secção 1.6 (tabela de pressupostos novos).

### 2.6.3 A perturbação conta no instante de partida da viagem

**Decisão.** Uma perturbação afeta uma viagem se a partida planeada da viagem, em hora de Lisboa, estiver dentro da vigência: início ≤ partida < fim efetivo, em que o fim efetivo é o menor entre o fim previsto e o encerramento. A regra está num só sítio (`repositorio._termina_depois` e, em SQL, `_SQL_TERMINA_DEPOIS`) e é a mesma no RF-04, RF-05, RF-06 e RF-12.

**Porquê.** O PR #49 fixa a regra: "se a partida planeada da viagem, em hora de Lisboa, estiver entre o início e o fim efetivo da perturbação. O início conta e o fim não. […] A viagem das 24:30 de sexta é avaliada no sábado às 00:30 (A-17)." A issue #13 dizia só "se estiver ativa à hora da viagem". Escolheu-se a partida, e não cada passagem, para que cada viagem tenha um só estado em todas as consultas (RF-04, RF-05 e RF-06): se cada passagem fosse avaliada à sua hora, a mesma viagem podia aparecer com estados diferentes conforme a página. As viagens da rede duram cerca de 25 minutos, por isso a diferença só aparece quando uma perturbação começa ou acaba a meio de uma viagem. É também a regra mais simples de testar e de explicar.
**Compromisso.** Uma perturbação que começa depois da partida não afeta essa viagem, mesmo que ela ainda esteja a circular.

### 2.6.4 Várias perturbações na mesma viagem

**Decisão.** O estado é o mais grave: cancelada > desviada > atrasada. Os efeitos combinam-se: conta o maior atraso, e as paragens não servidas são a união das dos desvios (A-08).

**Porquê.** A prioridade vem da issue #13 ("a prioridade é cancelada > desviada > atrasada"); a combinação dos efeitos, do PR #49 ("conta o maior atraso e a união das paragens não servidas"). Os atrasos não se somam: dois atrasos registados para a mesma viagem descrevem, quase sempre, o mesmo problema visto de âmbitos diferentes (por exemplo, um na linha e outro na paragem). Somá-los exageraria o atraso; o maior é a estimativa mais segura.

**Compromisso.** Se houver mesmo dois problemas independentes na mesma viagem, o atraso mostrado fica abaixo do real.

### 2.6.5 Viagem cancelada sem atraso nem paragens não servidas

**Decisão.** Uma viagem cancelada continua a aparecer no horário e nas próximas passagens, com o estado `cancelada`, mas com as horas planeadas, sem atraso e sem nenhuma passagem com `servida: false`, mesmo que haja também um atraso ou um desvio.

**Porquê.** "Uma viagem cancelada não se realiza: não tem atraso nem paragens não servidas" (`repositorio._efeito`, `repositorio.py:511`). O PR #49 diz o mesmo do atraso: "cancelamento → `cancelada`, e a viagem continua a aparecer, sem atraso nem horas ajustadas".

### 2.6.6 Os filtros do RF-12 incluem os outros âmbitos

**Decisão.** Em `GET /perturbacoes`, o filtro `linha` devolve as perturbações da linha, das suas paragens e das suas viagens; `paragem` devolve as da paragem, das linhas que a servem e das viagens que lá passam. As de âmbito `periodo` aparecem com qualquer filtro. Os dois filtros juntos têm de se cumprir ambos.

**Porquê.** As de âmbito `periodo` aparecem "com qualquer filtro, porque afetam todas as linhas e paragens" (PR #51). A issue #15 já pedia que o filtro por linha devolvesse "as perturbações das paragens e viagens dessa linha".

### 2.6.7 ID inexistente num filtro dá lista vazia

**Decisão.** No RF-12, um ID de linha ou paragem que não existe dá `[]`, sem as perturbações de âmbito `periodo`; um ID mal formado dá 422. É diferente do RF-05, em que uma paragem inexistente dá 404.

**Porquê.** "Sem resultados devolve uma lista vazia, não 404" (issue #15); "um ID que não existe dá `[]` (sem mostrar as perturbações da rede); um ID mal formado dá 422" (PR #51). No RF-05, a paragem inexistente dá 404 e a paragem sem mais passagens nesse dia dá `[]` (issue #11, PR #47). A diferença vem do tipo de pedido. O RF-05 consulta um recurso concreto (uma paragem): se esse recurso não existe, a resposta é 404. O RF-12 é uma coleção com filtros: um filtro sem correspondências dá uma lista vazia. Mostrar as perturbações de âmbito `periodo` para uma linha que não existe daria a entender que essa linha existe e está afetada.

### 2.6.8 Relay dentro do Core, com `SKIP LOCKED` e sem `mandatory`

**Decisão.** O relay do outbox é uma thread do próprio serviço que publica (o Core e, com a mesma cópia do código, o Bilhetes), que arranca no `lifespan`, e não um processo à parte. Reserva as linhas com `FOR UPDATE SKIP LOCKED`, não declara filas e publica sem `mandatory`.

**Porquê.**
- Sem processo à parte, "a promoção e o rollback do Core levam o relay junto" (`CLAUDE.md`): a versão do relay é sempre a do Core que escreveu os eventos.
- Com `SKIP LOCKED`, "duas instâncias do Core (o blue-green) não publicam a mesma linha" (PR #54).
- As filas são dos consumidores (`docs/convencao-eventos.md`), por isso o relay "não declara filas […] e publica sem `mandatory`" (PR #54).

**Limitações.**
- Sem nenhuma fila ligada, o broker confirma e descarta a mensagem, e a linha fica marcada como publicada: os eventos de antes de as Notificações declararem a sua fila não lhes chegam (PR #54).
- As linhas publicadas ficam no outbox. A limpeza periódica ficou para trabalho futuro (PR #54).
- Com duas instâncias do Core, a ordem entre perturbações não é garantida, e os consumidores usam o `ocorrido_em` (`deploy/prod/README.md`, "Um serviço em baixo").
- O relay usa o `BlockingConnection` do `pika` 1.5.0, marcado como obsoleto. Só sai no pika 2.0, e muda quando se atualizar (`CLAUDE.md`).

### 2.6.9 Web App sem CORS

**Decisão.** A Web App só chama caminhos relativos `/api/<serviço>/...`, no mesmo endereço do site. Encaminham-nos o nginx da frente em produção, o nginx do contentor da Web App na metro-dev e o proxy do Vite no portátil.

**Porquê.** "A Web App chama o Core sempre pelo mesmo endereço do site (/api/core), sem CORS" (issue #55; PR #56; `services/web/README.md`, "Como os pedidos chegam aos serviços (sem CORS)"). Sem pedidos de outra origem, os serviços não precisam de configuração CORS. Além disso, o código da Web App é igual nos três ambientes (portátil, metro-dev e produção), não há uma configuração de CORS que possa ficar demasiado permissiva, e o cabeçalho `Authorization` do login vai sempre para a mesma origem, sem pedidos *preflight*.

**Compromisso.** Cada ambiente precisa de um proxy: o Vite no portátil, o nginx do contentor da Web App na metro-dev e o nginx da frente na produção.

### 2.6.10 `data_servico` nas próximas passagens

**Decisão.** Cada próxima passagem (RF-05) traz `data_servico`, a data com que se consulta a viagem no RF-06.

**Porquê.** Depois da meia-noite, a data da `hora_prevista` não é a da viagem: a passagem das 00:40 de sábado é da viagem das 24:40 de sexta (A-17). O campo serve "para ligar ao detalhe da viagem também depois da meia-noite" (PR #56). É um campo novo, e nada foi removido.

### 2.6.11 O `aud` do token não é validado

**Decisão.** O Core valida `iss`, `typ` e `azp`, mas não o `aud`.

**Porquê.** "O realm não tem mapper de audiência" (`CLAUDE.md`; PR #50). O `azp` garante que o token foi pedido pelo cliente `web` ou pelo cliente `validador`, e cada um só traz os seus papéis (#86).

**Limitação.** Se o realm passar a ter mais clientes a pedir tokens para o Core, será preciso acrescentar um mapper de audiência e validar o `aud`.

### 2.6.12 O `BilheteEmitido` sem o identificador do passageiro

**Decisão.** O `BilheteEmitido` (issue #59) leva só `bilhete_id`, `tipo_bilhete_id` e `preco_pago_centimos` (2.5.2), sem o `passageiro_id`. A especificação atribui o evento ao Bilhetes ("Publica BilheteEmitido e BilheteValidado"), e a #59 publicou-o pelo outbox, com o mesmo envelope e o mesmo relay do Core.

**Porquê.** Dados pessoais mínimos (RNF-11, A-19): com o `passageiro_id`, cada consumidor guardaria um identificador pessoal e teria de o apagar no RF-55. Os consumidores atuais (a lotação do Core e as Notificações) não precisam dele: a lotação conta validações e as Notificações resolvem os afetados pelas subscrições. Se vier a haver um que precise, acrescenta-se o campo sem mudar a `versao` (acrescentar campos não muda a versão, 2.5.1 e `docs/convencao-eventos.md`).

**Limitação.** Os eventos de antes de um consumidor declarar a sua fila não lhe chegam (2.6.8).