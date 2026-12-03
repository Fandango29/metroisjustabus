-- Validações de bilhetes (serviço Bilhetes, RF-30 a RF-35, A-03, #86)
--
-- Só as validações aceites ficam aqui (RF-33): as recusadas não se registam. A revalidação do
-- mesmo bilhete na mesma viagem e data (A-03) é aceite, mas também não escreve nada.
--   - validador_id é o sub do token do validador; a mesma chave de idempotência do mesmo
--     validador nunca cria uma segunda validação (RF-33).
--   - Uma só validação registada por bilhete, viagem e data de serviço: a segunda barreira, na
--     base, contra a mesma viagem contada duas vezes.
--   - linha_id, viagem_id e paragem_id são os IDs da rede do Core, guardados tal como chegam
--     (sem chamar o Core, RNF-01). Um ID inexistente fica registado, e a lotação ignora-o.
--   - data_servico é a data da viagem no Core (a viagem das 24:40 é do dia anterior, A-17).
--   - validado_em é o instante enviado pelo validador; registado_em é o da escrita.
--   - consumiu_viagem: a validação tirou uma viagem a um bilhete com viagens contadas.
--
-- Só acrescenta (uma tabela nova): a versão anterior do serviço não a usa e não é afetada.
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base (#76). Não editar: cria um script novo.

CREATE TABLE IF NOT EXISTS validacoes (
    id                 UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    bilhete_id         INTEGER      NOT NULL REFERENCES bilhetes(id),
    tipo_bilhete_id    VARCHAR(20)  NOT NULL REFERENCES tipos_bilhete(id),
    validador_id       VARCHAR(64)  NOT NULL,
    chave_idempotencia VARCHAR(100) NOT NULL,
    linha_id           VARCHAR(10)  NOT NULL,
    viagem_id          VARCHAR(20)  NOT NULL,
    data_servico       DATE         NOT NULL,
    paragem_id         VARCHAR(10)  NOT NULL,
    validado_em        TIMESTAMPTZ  NOT NULL,
    registado_em       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    consumiu_viagem    BOOLEAN      NOT NULL,
    CONSTRAINT validacoes_chave_unica UNIQUE (validador_id, chave_idempotencia),
    CONSTRAINT validacoes_uma_por_viagem UNIQUE (bilhete_id, viagem_id, data_servico)
);

-- Consulta da atividade pelo staff (RF-35) e lotação. O filtro por bilhete usa o índice do
-- UNIQUE (bilhete_id, viagem_id, data_servico), que começa pelo bilhete_id.
CREATE INDEX IF NOT EXISTS validacoes_por_linha ON validacoes (linha_id, validado_em);
CREATE INDEX IF NOT EXISTS validacoes_por_viagem ON validacoes (viagem_id, data_servico);
CREATE INDEX IF NOT EXISTS validacoes_por_instante ON validacoes (validado_em);
