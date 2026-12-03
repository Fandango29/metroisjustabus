-- Lotação das viagens (serviço Core, RF-41, RF-44, #93)
--
-- ocupacao_viagens: a ocupação estimada de cada viagem num dia de serviço (A-17), aumentada por
-- cada BilheteValidado novo (o Core consome-o do RabbitMQ). A capacidade (RF-40) é a coluna
-- viagens.capacidade, que já existe (80 por omissão).
-- eventos_processados: os id_evento já tratados, para um evento repetido (entrega pelo menos
-- uma vez) não contar duas vezes (RF-44).
--
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base. Só acrescenta tabelas novas: a versão
-- anterior do Core continua a funcionar. Não editar: cria um script novo.

CREATE TABLE IF NOT EXISTS ocupacao_viagens (
    viagem_id    VARCHAR(20) NOT NULL REFERENCES viagens(id),
    data_servico DATE        NOT NULL,
    ocupacao     INTEGER     NOT NULL DEFAULT 0 CHECK (ocupacao >= 0),
    PRIMARY KEY (viagem_id, data_servico)
);

CREATE TABLE IF NOT EXISTS eventos_processados (
    id_evento   UUID        PRIMARY KEY,
    recebido_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
