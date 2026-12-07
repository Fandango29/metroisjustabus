-- Dados de demonstração da rede (serviço Core, #153)
--
-- Acrescenta 4 linhas (L3 a L6, num só sentido, como a L1 e a L2), 26 paragens (P21 a P46) e
-- viagens de hora a hora, das 06:00 às 23:00, nos três tipos de dia do 02 (util, sabado,
-- domingo_feriado): 216 viagens e 1836 horas de passagem. As linhas partilham paragens com a
-- L1 e a L2 (P01, P02, P03, P04, P05) e entre si (P28), para haver correspondências.
--
-- Só INSERT, num único comando: nada da L1, da L2 ou das suas paragens e viagens é alterado.
-- - paragens e linhas: ON CONFLICT (id) DO NOTHING. Uma paragem que já exista fica como está
--   (e a linha demo usa-a).
-- - sequências, viagens e horas: só nas linhas inseridas por este comando (RETURNING). Uma
--   linha L3 a L6 que já exista (criada pelo staff) não é tocada: fica sem sequência nem
--   viagens demo. Ao correr outra vez, nenhuma linha é nova e nada se insere.
-- - horas: só nas viagens inseridas por este comando (um ID de viagem que já exista noutra
--   linha é saltado, sem horas).
--
-- Os testes de integração do Core não o aplicam na base comum (comparam-na com app/dados.py):
-- tem testes próprios em services/core/tests/integracao/test_integracao_dados_demo.py.
--
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base. Só acrescenta dados: a versão
-- anterior do Core continua a funcionar. Não editar: cria um script novo.

WITH demo_linhas (linha_id, nome, paragens, desvios) AS (
    -- desvios: minutos desde a partida em cada paragem, pela ordem da linha
    VALUES
        ('L3', 'Estação Central - Bairro do Castelo',
            ARRAY['P01', 'P21', 'P22', 'P02', 'P23', 'P24', 'P25', 'P26'],
            ARRAY[0, 3, 6, 9, 13, 16, 19, 23]),
        ('L4', 'Universidade - Zona Industrial',
            ARRAY['P04', 'P27', 'P28', 'P02', 'P29', 'P30', 'P31', 'P32', 'P33'],
            ARRAY[0, 4, 8, 12, 16, 20, 24, 28, 33]),
        ('L5', 'Hospital - Praia pela Marginal',
            ARRAY['P03', 'P34', 'P35', 'P36', 'P37', 'P38', 'P05'],
            ARRAY[0, 4, 8, 13, 17, 21, 26]),
        ('L6', 'Estação Central - Aeródromo',
            ARRAY['P01', 'P39', 'P40', 'P41', 'P28', 'P42', 'P43', 'P44', 'P45', 'P46'],
            ARRAY[0, 4, 8, 11, 15, 19, 23, 27, 31, 36])
),
tipos (tipo_dia_id, letra) AS (
    VALUES ('util', 'U'), ('sabado', 'S'), ('domingo_feriado', 'D')
),
novas_paragens AS (
    INSERT INTO paragens (id, nome) VALUES
        ('P21', 'Rua Direita'),
        ('P22', 'Mercado Municipal'),
        ('P23', 'Largo da Sé'),
        ('P24', 'Castelo'),
        ('P25', 'Miradouro de São Brás'),
        ('P26', 'Bairro do Castelo'),
        ('P27', 'Residências Universitárias'),
        ('P28', 'Avenida da Liberdade'),
        ('P29', 'Biblioteca Municipal'),
        ('P30', 'Pavilhão Desportivo'),
        ('P31', 'Parque Tecnológico'),
        ('P32', 'Rotunda do Pinhal'),
        ('P33', 'Zona Industrial'),
        ('P34', 'Centro de Saúde'),
        ('P35', 'Quinta das Rosas'),
        ('P36', 'Escola Secundária'),
        ('P37', 'Avenida Marginal'),
        ('P38', 'Farol'),
        ('P39', 'Terminal Rodoviário'),
        ('P40', 'Bairro da Boavista'),
        ('P41', 'Igreja de Santo António'),
        ('P42', 'Centro Comercial'),
        ('P43', 'Cemitério'),
        ('P44', 'Vale do Mouro'),
        ('P45', 'Hangares'),
        ('P46', 'Aeródromo')
    ON CONFLICT (id) DO NOTHING
    RETURNING id
),
novas_linhas AS (
    INSERT INTO linhas (id, nome)
    SELECT linha_id, nome FROM demo_linhas
    ON CONFLICT (id) DO NOTHING
    RETURNING id
),
a_preencher AS (
    SELECT d.* FROM demo_linhas d JOIN novas_linhas n ON n.id = d.linha_id
),
novas_sequencias AS (
    INSERT INTO linha_paragens (linha_id, paragem_id, ordem)
    SELECT l.linha_id, s.paragem_id, s.ordem::INTEGER
    FROM a_preencher l
    CROSS JOIN LATERAL unnest(l.paragens) WITH ORDINALITY AS s (paragem_id, ordem)
    RETURNING linha_id
),
planeadas AS (
    SELECT
        l.linha_id || '-' || t.letra || '-' || lpad(h::TEXT, 2, '0') || '00' AS viagem_id,
        l.linha_id,
        t.tipo_dia_id,
        h * 60 AS partida_min,
        l.desvios
    FROM a_preencher l
    CROSS JOIN tipos t
    CROSS JOIN generate_series(6, 23) AS h
),
novas_viagens AS (
    INSERT INTO viagens (id, linha_id, tipo_dia_id, partida_min)
    SELECT viagem_id, linha_id, tipo_dia_id, partida_min FROM planeadas
    ON CONFLICT DO NOTHING
    RETURNING id
)
INSERT INTO viagem_horas (viagem_id, linha_id, ordem, minutos)
SELECT p.viagem_id, p.linha_id, d.ordem::INTEGER, p.partida_min + d.desvio
FROM planeadas p
JOIN novas_viagens n ON n.id = p.viagem_id
CROSS JOIN LATERAL unnest(p.desvios) WITH ORDINALITY AS d (desvio, ordem);
