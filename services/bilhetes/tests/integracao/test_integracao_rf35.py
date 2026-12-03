"""RF-35 contra um PostgreSQL real: os filtros, a ordem e a paginação em SQL.

As validações são inseridas pelo repositório (o mesmo caminho da API), em instantes diferentes.
A comparação com a memória usa a fixture dois_modos.
"""

from datetime import timedelta

from app import bilhetes, repositorio, validacao
from tests.apoio_validacao import cliente, comprar, pedido_lido
from tests.conftest import SUB_VALIDADOR


def _preparar(relogio, comprar_bilhete=comprar):
    """Dois bilhetes de 10 viagens e 4 validações em linhas, viagens e horas diferentes."""
    um = comprar_bilhete("DEZ_VIAGENS", chave="c1")
    outro = comprar_bilhete("DEZ_VIAGENS", chave="c2")
    casos = [
        (um, "L1", "L1-U-0700", 10),
        (outro, "L1", "L1-U-0700", 20),
        (um, "L2", "L2-U-0800", 60),
        (outro, "L2", "L2-U-0900", 60),  # empate no instante: desempata o id
    ]
    for numero, (bilhete, linha, viagem, minutos) in enumerate(casos):
        pedido = pedido_lido(
            bilhete["codigo"],
            relogio.agora + timedelta(minutes=minutos),
            viagem_id=viagem,
            linha_id=linha,
        )
        repositorio.validar_bilhete(SUB_VALIDADOR, f"k{numero}", pedido)
    return um, outro


def _filtros(**valores):
    return validacao.ler_filtros([(nome, str(valor)) for nome, valor in valores.items()])


def test_rf35_ordem_e_campos_na_base(base, staff, relogio):
    _preparar(relogio)
    resposta = cliente.get("/validacoes", headers=staff)
    assert resposta.status_code == 200
    itens = resposta.json()["validacoes"]
    assert [i["validado_em"][11:16] for i in itens] == ["10:00", "10:00", "09:20", "09:10"]
    empatados = [i["validacao_id"] for i in itens[:2]]
    assert empatados == sorted(empatados)
    assert all("codigo" not in i and "validador_id" not in i for i in itens)


def test_rf35_filtros_na_base(base, relogio):
    um, outro = _preparar(relogio)
    assert len(repositorio.listar_validacoes(_filtros(bilhete_id=um["id"]))[0]) == 2
    assert len(repositorio.listar_validacoes(_filtros(linha_id="L2"))[0]) == 2
    [so_uma], _ = repositorio.listar_validacoes(_filtros(viagem_id="L2-U-0900"))
    assert so_uma["bilhete_id"] == outro["id"]
    periodo = _filtros(desde="2026-12-01T09:20:00Z", ate="2026-12-01T10:00:00Z")
    [no_periodo], _ = repositorio.listar_validacoes(periodo)
    assert no_periodo["linha_id"] == "L1"
    juntos = _filtros(bilhete_id=um["id"], linha_id="L1", viagem_id="L1-U-0700")
    assert len(repositorio.listar_validacoes(juntos)[0]) == 1


def test_rf35_paginacao_na_base(base, relogio):
    _preparar(relogio)
    pagina_1, seguinte_1 = repositorio.listar_validacoes(_filtros(limite=3))
    pagina_2, seguinte_2 = repositorio.listar_validacoes(_filtros(limite=3, pagina=2))
    assert (len(pagina_1), seguinte_1, len(pagina_2), seguinte_2) == (3, True, 1, False)
    assert {v["id"] for v in pagina_1}.isdisjoint({v["id"] for v in pagina_2})


def test_rf35_mesmo_resultado_em_memoria_e_na_base(dois_modos, relogio, monkeypatch):
    comprados = []

    def comprar_nos_dois(tipo_id, chave):
        """O mesmo bilhete (o mesmo código, id 1, 2...) em memória e na base."""
        codigo = f"codigo-{chave}"
        monkeypatch.setattr(bilhetes, "gerar_codigo", lambda: codigo)
        dois_modos(repositorio.comprar_bilhete, "p1", chave, tipo_id)
        comprados.append(codigo)
        return {"codigo": codigo, "id": len(comprados)}

    um, _ = _preparar_nos_dois(dois_modos, relogio, comprar_nos_dois)
    for filtros in (
        _filtros(),
        _filtros(bilhete_id=um["id"]),
        _filtros(linha_id="L2"),
        _filtros(limite=1, pagina=2),
        _filtros(desde="2026-12-01T09:15:00Z"),
        _filtros(ate="2026-12-01T09:15:00Z"),
    ):
        em_memoria, na_base = dois_modos(repositorio.listar_validacoes, filtros)
        assert _sem_ids(em_memoria) == _sem_ids(na_base)


def _preparar_nos_dois(dois_modos, relogio, comprar_bilhete):
    """Compra e valida nos dois modos, com os mesmos dados (sem empates no instante, porque o
    desempate pelo uuid seria diferente em cada modo)."""
    um = comprar_bilhete("DEZ_VIAGENS", "c1")
    outro = comprar_bilhete("DEZ_VIAGENS", "c2")
    casos = [
        (um, "L1", "L1-U-0700", 10),
        (outro, "L1", "L1-U-0700", 20),
        (um, "L2", "L2-U-0800", 60),
        (outro, "L2", "L2-U-0900", 90),
    ]
    for numero, (bilhete, linha, viagem, minutos) in enumerate(casos):
        pedido = pedido_lido(
            bilhete["codigo"],
            relogio.agora + timedelta(minutes=minutos),
            viagem_id=viagem,
            linha_id=linha,
        )
        dois_modos(repositorio.validar_bilhete, SUB_VALIDADOR, f"k{numero}", pedido)
    return um, outro


def _sem_ids(resultado):
    """Os uuid das validações diferem entre memória e base; o resto (e a ordem) é igual."""
    lista, tem_seguinte = resultado
    return [
        (v["bilhete_id"], v["linha_id"], v["viagem_id"], v["validado_em"], v["data_servico"])
        for v in lista
    ], tem_seguinte
