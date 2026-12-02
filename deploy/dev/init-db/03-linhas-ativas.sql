-- Linhas ativas e inativas (serviço Core, A-15)
--
-- As linhas nunca se apagam: desativam-se (ativa = FALSE). Uma linha inativa deixa de
-- aparecer nas linhas que servem uma paragem (RF-03).
--
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base (#76). Não editar: cria um script novo.

ALTER TABLE linhas ADD COLUMN IF NOT EXISTS ativa BOOLEAN NOT NULL DEFAULT TRUE;
