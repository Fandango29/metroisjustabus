-- Paragens ativas e inativas (serviço Core, RF-15, A-15, #91)
--
-- As paragens nunca se apagam: desativam-se (ativa = FALSE). Só se desativa uma paragem que
-- não está na sequência de nenhuma linha ativa (pressuposto novo da #91).
--
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base. Só acrescenta uma coluna com valor por
-- omissão: a versão anterior do Core continua a funcionar. Não editar: cria um script novo.

ALTER TABLE paragens ADD COLUMN IF NOT EXISTS ativa BOOLEAN NOT NULL DEFAULT TRUE;
