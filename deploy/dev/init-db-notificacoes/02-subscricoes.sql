-- Subscrições e preferências de notificação (RF-52 a RF-54, #92).
--
-- O passageiro_id é o `sub` do token do Keycloak (RNF-11): nenhum outro dado pessoal.
-- O alvo_id não é confirmado no Core (RNF-01): só se guarda, com o formato validado pelo serviço.
-- A coluna `ativa` fica para a #96 marcar as subscrições de uma linha ou paragem desativada (A-15).

CREATE TABLE subscricoes (
    id            INTEGER     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    passageiro_id TEXT        NOT NULL,
    tipo          TEXT        NOT NULL CHECK (tipo IN ('linha', 'paragem', 'viagem')),
    alvo_id       VARCHAR(20) NOT NULL CHECK (alvo_id ~ '^[A-Za-z0-9_-]{1,20}$'),
    ativa         BOOLEAN     NOT NULL DEFAULT TRUE,
    criada_em     TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Subscrever duas vezes a mesma coisa não duplica; o índice serve também as consultas por passageiro
    CONSTRAINT subscricoes_unica UNIQUE (passageiro_id, tipo, alvo_id)
);

CREATE TABLE preferencias (
    passageiro_id TEXT        PRIMARY KEY,
    canais        TEXT[]      NOT NULL,
    tipos_evento  TEXT[]      NOT NULL,
    atualizada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT preferencias_canais_validos
        CHECK (cardinality(canais) > 0 AND canais <@ ARRAY['app', 'email']),
    CONSTRAINT preferencias_tipos_validos
        CHECK (cardinality(tipos_evento) > 0
               AND tipos_evento <@ ARRAY['perturbacao', 'horario', 'rede'])
);
