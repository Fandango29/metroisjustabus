"""RF-22, RF-25, RF-26: o bilhete em si, sem base de dados.

Ponto único do código, da validade e do estado do bilhete. Este módulo não importa nada da app,
para o repositório o poder usar.

Estado (RF-25, A-01): nunca é lido da base, é sempre calculado por calcular_estado a partir dos
dados do bilhete e do instante (o `expirado` depende do relógio). A coluna `estado` da tabela só
recebe `emitido` na compra e não é lida.

Validade (A-01 e os pressupostos da #27):
- Nos bilhetes com viagens contadas (simples, 10 viagens), começa na compra e é escrita pela
  própria compra (validade_na_compra): fica congelada, como o preço pago.
- Nos passes (viagens ilimitadas: diário, mensal), começa na primeira validação. Até lá, o passe
  fica emitido e não expira.
- validade_minutos soma-se em tempo real (24 h reais também no dia da mudança de hora); o mês
  civil vai até às 00:00 do dia 1 do mês seguinte, em hora de Lisboa (A-17). O fim é exclusivo.

Ponto da validação (RF-34, onda 2): uma validação aceite só muda dados, nunca o estado. Na
primeira, escreve primeira_validacao_em e, nos passes, inicio_validade = instante e
fim_validade = fim_da_validade(tipo, instante); nos bilhetes com viagens, tira uma a
viagens_restantes. O estado muda sozinho, por calcular_estado.
"""

import secrets
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

# A-17: as horas da rede são de Lisboa
FUSO = ZoneInfo("Europe/Lisbon")

# RF-25: na compra o bilhete fica emitido (ainda não usado)
ESTADO_INICIAL = "emitido"
EMITIDO = ESTADO_INICIAL
ATIVO = "ativo"
ESGOTADO = "esgotado"
EXPIRADO = "expirado"

# RF-26, A-11: 16 bytes aleatórios (128 bits), 22 caracteres URL-safe (cabe no VARCHAR(64))
BYTES_CODIGO = 16


def agora() -> datetime:
    """A-17: o instante atual em hora de Lisboa. É o único "agora" do serviço: os testes
    substituem-no (bilhetes.agora)."""
    return datetime.now(FUSO)


def gerar_codigo() -> str:
    """RF-26: código único e não adivinhável do bilhete (o que o validador lê, A-11).

    Vem do módulo secrets (gerador criptográfico), nunca do random, e não é sequencial. A
    unicidade é garantida pela restrição UNIQUE da base: numa colisão, o repositório pede outro.
    """
    return secrets.token_urlsafe(BYTES_CODIGO)


def comeca_na_compra(viagens) -> bool:
    """A-01: a validade começa na compra nos bilhetes com viagens contadas, e na primeira
    validação nos passes (viagens ilimitadas, None)."""
    return viagens is not None


def fim_da_validade(validade_tipo: str, validade_minutos, inicio: datetime) -> datetime:
    """A-01, A-17: fim (exclusivo) da validade que começa em `inicio`.

    'minutos' soma os minutos em tempo real; 'mes_civil' acaba às 00:00 do dia 1 do mês seguinte
    ao de `inicio` em hora de Lisboa. Devolve sempre um instante em hora de Lisboa.
    """
    if inicio.tzinfo is None:
        raise ValueError("inicio sem fuso horário")
    if validade_tipo == "minutos":
        # Em UTC: com o mesmo fuso, o Python somaria horas de relógio (23 ou 25 h reais)
        return (inicio.astimezone(UTC) + timedelta(minutes=validade_minutos)).astimezone(FUSO)
    if validade_tipo == "mes_civil":
        local = inicio.astimezone(FUSO)
        ano, mes = (local.year + 1, 1) if local.month == 12 else (local.year, local.month + 1)
        return datetime(ano, mes, 1, tzinfo=FUSO)
    raise ValueError("validade_tipo desconhecido")


def validade_na_compra(tipo, comprado_em: datetime):
    """A-01: (inicio_validade, fim_validade) escritos na compra; (None, None) nos passes."""
    if not comeca_na_compra(tipo["viagens"]):
        return None, None
    fim = fim_da_validade(tipo["validade_tipo"], tipo["validade_minutos"], comprado_em)
    return comprado_em, fim


def calcular_estado(bilhete, instante: datetime) -> str:
    """RF-25: o estado do bilhete no instante dado.

    Por esta ordem: esgotado (sem viagens restantes, mesmo depois do fim da validade); expirado
    (o fim da validade já passou); emitido (ainda sem nenhuma validação); ativo (o resto).
    """
    if instante.tzinfo is None:
        raise ValueError("instante sem fuso horário")
    if bilhete["viagens_restantes"] == 0:
        return ESGOTADO
    fim = bilhete["fim_validade"]
    # Em UTC: com o mesmo fuso, o Python compara horas de relógio (erra na hora repetida)
    if fim is not None and instante.astimezone(UTC) >= fim.astimezone(UTC):
        return EXPIRADO
    if bilhete["primeira_validacao_em"] is None:
        return EMITIDO
    return ATIVO


def _em_lisboa(instante):
    """A-17: instante em ISO 8601 em hora de Lisboa, com o offset; None fica None."""
    return None if instante is None else instante.astimezone(FUSO).isoformat()


def representacao(bilhete, instante: datetime) -> dict:
    """RF-22, RF-24, RF-25: o bilhete como a API o devolve ao passageiro (sem a chave nem o
    passageiro_id), com o estado calculado no instante dado e a validade em hora de Lisboa
    (vazia nos passes ainda não validados)."""
    return {
        "id": bilhete["id"],
        "codigo": bilhete["codigo"],
        "tipo_id": bilhete["tipo_id"],
        "estado": calcular_estado(bilhete, instante),
        "viagens_restantes": bilhete["viagens_restantes"],
        "inicio_validade": _em_lisboa(bilhete["inicio_validade"]),
        "fim_validade": _em_lisboa(bilhete["fim_validade"]),
        "preco_pago_centimos": bilhete["preco_pago_centimos"],
    }
