-- Notificações enviadas aos passageiros (RF-60 a RF-62, #96). Só acrescenta.
--
-- Uma linha por passageiro, evento e canal: a restrição UNIQUE é a barreira do RF-62 (um evento
-- repetido não cria nada). O passageiro_id é o `sub` do token (RNF-11). O texto usa só IDs da
-- rede; nunca se guarda um endereço de email (o canal `email` é simulado).
-- O canal `app` é a caixa de entrada que o passageiro lê com GET /notificacoes.

CREATE TABLE notificacoes (
    id            BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    passageiro_id TEXT        NOT NULL,
    id_evento     UUID        NOT NULL,
    canal         TEXT        NOT NULL CHECK (canal IN ('app', 'email')),
    tipo_evento   TEXT        NOT NULL CHECK (tipo_evento IN ('perturbacao', 'horario', 'rede')),
    texto         TEXT        NOT NULL CHECK (char_length(texto) BETWEEN 1 AND 200),
    estado        TEXT        NOT NULL CHECK (estado IN ('entregue', 'simulado')),
    criada_em     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT notificacoes_unica UNIQUE (passageiro_id, id_evento, canal)
);

-- A caixa de entrada: as de um passageiro e canal, das mais recentes para as mais antigas
CREATE INDEX notificacoes_caixa ON notificacoes (passageiro_id, canal, criada_em DESC, id DESC);
