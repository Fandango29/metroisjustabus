-- Outbox dos eventos do Bilhetes (RF-22, RNF-04, #59)
--
-- A mesma tabela e o mesmo índice do outbox do Core (deploy/dev/init-db/02-horarios-perturbacoes.sql):
-- o envelope, a escrita (app/envelope.py) e o relay (app/relay.py) são cópias iguais nos dois
-- serviços. A compra escreve aqui o BilheteEmitido na mesma transação do bilhete, e o relay
-- publica-o no RabbitMQ.
--
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base (#76). Não editar: cria um script novo.

CREATE TABLE IF NOT EXISTS outbox (
    evento_id    UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo         VARCHAR(50) NOT NULL,
    conteudo     JSONB       NOT NULL,
    criado_em    TIMESTAMPTZ NOT NULL DEFAULT now(),
    publicado_em TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS outbox_por_publicar
    ON outbox (criado_em)
    WHERE publicado_em IS NULL;
