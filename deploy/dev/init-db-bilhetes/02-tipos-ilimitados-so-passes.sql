-- Viagens ilimitadas só nos passes (serviço Bilhetes, RF-21, A-01)
--
-- Um tipo com viagens ilimitadas (viagens vazio) é um passe: vale no mês civil ou durante
-- pelo menos 24 horas (1440 minutos), como o passe diário e o passe mensal do A-01. Um tipo
-- de 60 minutos com viagens ilimitadas é recusado. A API aplica a mesma regra antes de
-- escrever (services/bilhetes/app/repositorio.py); esta é a defesa na base.
--
-- Os tipos iniciais do 01-bilhetes.sql já cumprem a regra.
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base (#76). Não editar: cria um script novo.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'tipos_bilhete_ilimitado_so_passes'
          AND conrelid = 'tipos_bilhete'::regclass
    ) THEN
        -- COALESCE: um CHECK que dá NULL deixaria passar a linha
        ALTER TABLE tipos_bilhete
            ADD CONSTRAINT tipos_bilhete_ilimitado_so_passes
            CHECK (
                viagens IS NOT NULL
                OR validade_tipo = 'mes_civil'
                OR COALESCE(validade_minutos, 0) >= 1440
            );
    END IF;
END
$$;
