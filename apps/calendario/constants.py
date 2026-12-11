"""Códigos de domínio do calendário (tipos, modalidades, status)."""

from enum import IntEnum

from apps.core.constants import Aplicacao, Periodo, TipoFeriado

PAGINACAO_INVALIDA = "PAGINACAO_INVALIDA"

TIPO_CALENDARIO_INVALIDO = "TIPO_CALENDARIO_INVALIDO"

TAMANHO_MAXIMO_NOME = 50
TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE = 100

PERIODOS_CHOICES = (
    (Periodo.ANUAL.value, "Anual"),
    (Periodo.SEMESTRAL.value, "Semestral"),
)
DESCRICAO_PERIODO: dict[int, str] = dict(PERIODOS_CHOICES)

APLICACOES_CHOICES = (
    (Aplicacao.SGP.value, "SGP"),
    (Aplicacao.SONDAGEM_APLICACAO.value, "Sondagem Aplicação"),
    (Aplicacao.SONDAGEM_DIGITACAO.value, "Sondagem Digitação"),
)

NUMERO_PAGINA_PADRAO = 1
NUMERO_REGISTROS_PADRAO = 10
NUMERO_REGISTROS_MAXIMO = 100


class AbrangenciaFeriado(IntEnum):
    """Alcance do feriado, como no legado."""

    NACIONAL = 1
    ESTADUAL = 2
    MUNICIPAL = 3


TIPO_FERIADO_INVALIDO = "TIPO_FERIADO_INVALIDO"
TIPO_FERIADO_FILTRO_INVALIDO = "TIPO_FERIADO_FILTRO_INVALIDO"

ANO_FERIADO_FIXO = 1900
"""Ano gravado nos feriados fixos, convenção do legado."""

TAMANHO_MAXIMO_NOME_FERIADO = 50
"""Tamanho máximo do nome, igual à coluna ``nome``."""

ABRANGENCIAS_FERIADO_CHOICES = (
    (AbrangenciaFeriado.NACIONAL.value, "Nacional"),
    (AbrangenciaFeriado.ESTADUAL.value, "Estadual"),
    (AbrangenciaFeriado.MUNICIPAL.value, "Municipal"),
)
TIPOS_FERIADO_CHOICES = (
    (TipoFeriado.FIXO.value, "Fixo"),
    (TipoFeriado.MOVEL.value, "Móvel"),
)
