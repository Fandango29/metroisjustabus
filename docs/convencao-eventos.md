# Convenção de eventos

## Transporte
- Exchange `metro.eventos`, do tipo topic, durável.
- Routing key `<serviço>.<entidade>.<ação>`, em minúsculas e sem acentos. Ex.: `core.perturbacao.alterada`.
- Cada consumidor tem a sua fila durável, com uma dead-letter queue. Ex.: `notificacoes.eventos`, ligada a `core.perturbacao.alterada`, `core.horario.alterado` e `core.rede.alterada` (sem dead-letter queue por enquanto).
- Mensagens persistentes (delivery_mode 2), `content_type: application/json`.

## Nome do evento
- PascalCase em português, sem acentos no código: `PerturbacaoAlterada` (na especificação: PerturbaçãoAlterada).

## Envelope (igual em todos os eventos)
```json
{
  "id_evento": "uuid4",
  "tipo": "PerturbacaoAlterada",
  "versao": 1,
  "ocorrido_em": "2026-11-30T10:15:00Z",
  "origem": "core",
  "correlation_id": "o X-Correlation-ID do pedido que originou o evento",
  "dados": { ... }
}
```
- As propriedades AMQP repetem o essencial: `message_id` = id_evento, `correlation_id` = correlation_id, `type` = tipo.

## correlation_id
- Quem publica guarda o `obter_correlation_id()` do pedido na linha do outbox, no momento em que o evento é criado.
- O relay do outbox publica com esse valor, e não com um novo.
- Quem consome põe esse valor no contexto dos logs enquanto processa a mensagem (RNF-12).

## Garantias
- Pelo menos uma vez (outbox): os consumidores têm de ser idempotentes pelo `id_evento` (tabela de eventos já processados).
- A ordem não é garantida entre perturbações diferentes. Para a mesma perturbação, usar `ocorrido_em` para descartar versões antigas.

## Versões
- Acrescentar campos não muda a versão. Remover ou mudar o significado de um campo → `versao` + 1.

## BilheteValidado: `dados` (#86)
- Origem `bilhetes`, routing key `bilhetes.bilhete.validado`. Um evento por validação aceite nova (RF-34); nunca numa recusada, na repetição do mesmo pedido (RF-33) nem na revalidação na mesma viagem (A-03).
- `ocorrido_em` = o instante da validação (o que o validador enviou).
- `dados`, uma lista fixa:
  - `validacao_id`: UUID da validação (para a idempotência de quem consome, além do `id_evento`);
  - `tipo_bilhete_id`;
  - `linha_id`, `viagem_id`, `data_servico` (AAAA-MM-DD, a data da viagem no Core, A-17) e `paragem_id`, tal como vieram no pedido (IDs da rede do Core, não confirmados com o Core);
  - `validado_em`: o mesmo instante, em UTC com `Z`.
- Ficam de fora o código do bilhete (a credencial do QR), o `passageiro_id`, o `validador_id` e o `bilhete_id`: juntar o `bilhete_id` às viagens permitiria seguir as deslocações de uma pessoa (A-19), e a lotação não precisa dele.

## Consumidor da lotação do Core (#93)
- O Core consome o `BilheteValidado` (RF-41), numa thread do próprio serviço (`app/lotacao.py`). Fila durável `core.lotacao`, ligada a `bilhetes.bilhete.validado` na exchange `metro.eventos`; declarada pelo consumidor em cada ligação (o relay não declara filas). `prefetch` 10 e ack manual.
- Idempotência (RF-44): numa só transação, `INSERT INTO eventos_processados (id_evento) ON CONFLICT DO NOTHING`; só se a linha for nova se soma 1 em `ocupacao_viagens (viagem_id, data_servico)`. O ack só vem **depois** do commit: se a base falhar, a mensagem não é confirmada e é entregue outra vez.
- Mensagem malformada, de outro tipo ou de uma `versao` que o Core não conhece (só conhece a 1): aviso nos logs, só com o motivo (nunca o corpo), e ack, para não ficar em ciclo. Sem dead-letter queue neste consumidor. Uma `viagem_id` que o Core não conhece também é ignorada (aviso) e o evento fica como processado.
- Ligação perdida: espera crescente 1, 2, 4… até 60 s (com até +20% ao acaso). O `correlation_id` do evento vai nos logs do consumidor como `evento_correlation_id`.

## RedeAlterada: `dados` (#91)
- Origem `core`, routing key `core.rede.alterada`. Um evento por escrita do staff que muda a rede (RF-15, RF-16); nunca numa escrita recusada nem numa que não muda nada (desativar de novo, o mesmo nome, a mesma sequência).
- Separado do `HorarioAlterado` (`core.horario.alterado`, ver abaixo): as Notificações tratam as desativações da rede de outra forma (A-15), e cada fila liga-se só ao que lhe interessa.
- `ocorrido_em` = o instante da escrita (a escrita é publicada logo, sem rascunho).
- `dados`, uma lista fixa:
  - `acao`: `paragem_criada` | `paragem_alterada` | `paragem_desativada` | `linha_criada` | `linha_alterada` | `linha_desativada` | `sequencia_alterada`;
  - `paragem_id`: nas ações de paragem; `null` nas outras;
  - `linha_id`: nas ações de linha e da sequência; `null` nas outras;
  - `campos`: os nomes dos campos escritos, por ordem alfabética (`nome`; `nome` e `paragens` na criação de uma linha; `ativa` nas desativações; `paragens` na sequência).
- Sem nomes, sem a sequência e sem o `sub` do staff: o consumidor lê o estado atual pela API pública (`GET /paragens/{id}`, `GET /linhas/{id}/paragens`).

## HorarioAlterado: `dados` (#91)
- Origem `core`, routing key `core.horario.alterado`. Um evento por escrita do staff que muda os horários (RF-17, RF-18); nunca numa escrita recusada nem numa que não muda nada (o mesmo nome, as mesmas horas, a mesma exceção, desativar de novo). Cada escrita é publicada logo, sem rascunho: "publicada" = transação confirmada.
- `ocorrido_em` = o instante da escrita.
- `dados`, uma lista fixa (o que não se aplica à ação vai a `null`):
  - `acao`: `viagem_criada` | `viagem_alterada` | `viagem_desativada` | `tipo_dia_criado` | `tipo_dia_alterado` | `excecao_definida`;
  - `viagem_id`, `linha_id` e `tipo_dia_id`: nas ações da viagem (`tipo_dia_id` o da viagem depois da escrita); só o `tipo_dia_id` nas do tipo de dia; nas exceções, o `tipo_dia_id` novo;
  - `data`: AAAA-MM-DD, só em `excecao_definida`;
  - `campos`: os nomes dos campos escritos, por ordem alfabética (`nome`; `horas`, `linha_id` e `tipo_dia_id` na criação de uma viagem; os que mudam num PATCH; `ativa` nas desativações; `descricao` e `tipo_dia_id` nas exceções).
- Sem nomes, sem horas e sem o `sub` do staff: o consumidor lê o estado atual pela API pública (`GET /linhas/{id}/horario`, `GET /viagens/{id}`).

## PerturbacaoAlterada: `dados` (a confirmar com o modelo da #8)
- `perturbacao_id`
- `acao`: registada | alterada | encerrada
- os campos da perturbação tal como estão no modelo: tipo, linhas e paragens afetadas, início, fim, minutos de atraso, descrição

## Consumidor das notificações (#96)
- As Notificações consomem o `PerturbacaoAlterada`, o `HorarioAlterado` e o `RedeAlterada` numa thread do próprio serviço (`app/consumidor.py`). Fila durável `notificacoes.eventos`, ligada a `core.perturbacao.alterada`, `core.horario.alterado` e `core.rede.alterada` na exchange `metro.eventos`; declarada pelo consumidor em cada ligação (o relay não declara filas). `prefetch` 10 e ack manual **depois** do commit.
- Os passageiros afetados (RF-60) são os que têm uma subscrição **ativa** num destes alvos:
  - perturbação (`ambito` `linha`, `paragem` ou `viagem` e `elemento_id`): o próprio elemento; numa linha, também as viagens dessa linha no horário de hoje (`GET /linhas/{id}/horario` do Core); numa paragem, também as linhas que passam nela (`GET /paragens/{id}` do Core, subscrição indireta). O âmbito `periodo` é a rede inteira (A-23): todos os passageiros com pelo menos uma subscrição ativa, uma vez cada um;
  - horário: a `viagem_id` e a `linha_id` do evento (as que não forem `null`);
  - rede: a `paragem_id` ou a `linha_id` do evento; nas ações `paragem_desativada` e `linha_desativada`, as subscrições desse alvo passam a inativas (A-15) na mesma transação, depois de notificadas.
- As leituras do Core têm tempo limite de 5 s (`CORE_URL`). Se o Core não responder, a mensagem **não** é confirmada: o broker devolve-a e volta a ser tratada passada a espera (1, 2, 4… até 60 s). Um 404 do Core conta como "nada a acrescentar".
- Preferências (RF-61): só os tipos `perturbacao`, `horario` e `rede` escolhidos e só os canais escolhidos; sem registo, o valor por omissão (`app`, todos os tipos). `app` grava na caixa de entrada (`GET /notificacoes`); `email` é simulado (estado `simulado`, nada enviado, nenhum endereço guardado). Cada canal é uma classe de `app/envio.py`.
- Idempotência (RF-62): `UNIQUE (passageiro_id, id_evento, canal)` com `INSERT … ON CONFLICT DO NOTHING` na mesma transação; o canal só é chamado para as notificações novas. Um evento repetido não cria nada nem reenvia.
- Texto curto só com IDs da rede (p. ex. `Perturbação na linha L1`, `Paragem P1 desativada`), sem dados pessoais. Mensagem malformada, de outro tipo ou de uma `versao` desconhecida (só conhece a 1): aviso só com o motivo e ack.
