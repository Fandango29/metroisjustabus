"""Consulta pública dos tipos de bilhete no ambiente de dev (RF-20). Só leitura."""

from apoio import obter_json


def test_rf20_tipos_de_bilhete_ativos_com_preco_em_centimos(cliente):
    tipos = obter_json(cliente, "bilhetes", "/tipos-bilhete")
    assert isinstance(tipos, list) and tipos, "o dev não tem tipos de bilhete ativos"
    for tipo in tipos:
        assert tipo["ativo"] is True
        # Cêntimos inteiros, nunca float (o bool também é int em Python)
        preco = tipo["preco_centimos"]
        assert type(preco) is int and preco > 0
        assert tipo["validade_tipo"] in {"minutos", "mes_civil"}
        assert tipo["nome"] and tipo["condicoes"]
        assert "viagens" in tipo
