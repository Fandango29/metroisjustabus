-- Linhas ativas e inativas (serviço Core, A-15)
--
-- As linhas nunca se apagam: desativam-se (ativa = FALSE). Uma linha inativa deixa de
-- aparecer nas linhas que servem uma paragem (RF-03).
--
-- Pode correr numa base que já tem dados: a coluna só é criada se não existir.
-- O Postgres só corre este script ao criar o volume; numa base existente aplica-se à mão,
-- com o psql do contentor (ver deploy/dev/README.md e deploy/prod/README.md):
--   docker compose exec -T core-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < init-db/03-linhas-ativas.sql

ALTER TABLE linhas ADD COLUMN IF NOT EXISTS ativa BOOLEAN NOT NULL DEFAULT TRUE;
