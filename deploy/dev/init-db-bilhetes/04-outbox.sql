-- Outbox dos eventos do Bilhetes (RF-22, RNF-04, #59)
--
-- A mesma tabela e o mesmo índice do outbox do Core (deploy/dev/init-db/02-horarios-perturbacoes.sql):
-- o envelope, a escrita (app/envelope.py) e o relay (app/relay.py) são cópias iguais nos dois
-- serviços. A compra escreve aqui o BilheteEmitido na mesma transação do bilhete, e o relay
-- publica-o no RabbitMQ.
--
-- Pode correr numa base que já tem dados, e mais do que uma vez: a tabela e o índice só são
-- criados se não existirem, e não toca nas outras tabelas.
-- O Postgres só corre este script ao criar o volume; numa base existente aplica-se à mão, com o
-- psql do contentor, ANTES do deploy do Bilhetes que traz a #59 (sem a tabela, a compra dá 500):
--   docker compose exec -T bilhetes-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db-bilhetes/04-outbox.sql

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
