-- Estado e validade dos bilhetes (serviço Bilhetes, RF-25, A-01, #27)
--
-- O estado do bilhete é calculado no momento da consulta (services/bilhetes/app/bilhetes.py,
-- calcular_estado), a partir destes dados:
--   - primeira_validacao_em: vazio até à primeira validação aceite (RF-34, onda 2). Distingue um
--     bilhete emitido de um ativo, também nos bilhetes com viagens, cuja validade começa na compra.
--   - inicio_validade e fim_validade: nos bilhetes com viagens contadas (simples, 10 viagens), a
--     validade começa na compra e é escrita pela própria compra; nos passes (viagens ilimitadas)
--     fica vazia até à primeira validação.
--
-- O acerto só escreve nos bilhetes com viagens que ainda não têm fim de validade (os comprados
-- antes da #27). Usa a validade atual do tipo, em hora de Lisboa (A-17).
-- Aplicado pelo deploy/dev/migrar.sh, uma vez por base (#76). Não editar: cria um script novo.

ALTER TABLE bilhetes ADD COLUMN IF NOT EXISTS primeira_validacao_em TIMESTAMPTZ;

-- Bilhetes com viagens comprados antes da #27: a validade começa na compra
UPDATE bilhetes AS b
SET inicio_validade = b.comprado_em,
    fim_validade = CASE t.validade_tipo
        WHEN 'minutos' THEN b.comprado_em + make_interval(mins => t.validade_minutos)
        -- 00:00 do dia 1 do mês seguinte, em hora de Lisboa
        ELSE (date_trunc('month', b.comprado_em AT TIME ZONE 'Europe/Lisbon')
              + INTERVAL '1 month') AT TIME ZONE 'Europe/Lisbon'
    END
FROM tipos_bilhete AS t
WHERE t.id = b.tipo_id
  AND b.viagens_restantes IS NOT NULL
  AND b.fim_validade IS NULL;
