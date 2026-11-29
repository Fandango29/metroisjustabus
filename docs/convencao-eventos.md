# Convenção de eventos

## Transporte
- Exchange `metro.eventos`, do tipo topic, durável.
- Routing key `<serviço>.<entidade>.<ação>`, em minúsculas e sem acentos. Ex.: `core.perturbacao.alterada`.
- Cada consumidor tem a sua fila durável, com uma dead-letter queue. Ex.: `notificacoes.perturbacoes`, ligada a `core.perturbacao.*`, e `notificacoes.perturbacoes.dlq`.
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

## PerturbacaoAlterada: `dados` (a confirmar com o modelo da #8)
- `perturbacao_id`
- `acao`: registada | alterada | encerrada
- os campos da perturbação tal como estão no modelo: tipo, linhas e paragens afetadas, início, fim, minutos de atraso, descrição
