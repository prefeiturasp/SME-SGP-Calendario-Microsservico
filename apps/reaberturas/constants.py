"""Códigos de domínio da reabertura de fechamento."""

from enum import IntEnum, StrEnum
from typing import Final

from apps.core.constants import ModalidadeTipoCalendario


class StatusReabertura(IntEnum):
    """Situação do status de reabertura."""

    APROVADA = 1
    AGUARDANDO_APROVACAO = 2
    RECUSADA = 3


class Abrangencia(StrEnum):
    """Alcance da reabertura, derivado da DRE e da UE informadas."""

    REDE = "REDE"
    DRE = "DRE"
    UE = "UE"


MODALIDADES_SEMESTRAIS: Final = frozenset(
    {ModalidadeTipoCalendario.EJA, ModalidadeTipoCalendario.CELP}
)
"""Modalidades que passaram a ter dois bimestres por calendário."""

ULTIMO_ANO_COM_QUATRO_BIMESTRES_SEMESTRAIS: Final = 2021
"""Até este ano, EJA e CELP ainda tinham quatro bimestres."""

QUANTIDADE_BIMESTRES_ANUAL: Final = 4
QUANTIDADE_BIMESTRES_SEMESTRAL: Final = 2

APLICACAO_SGP: Final = 1
"""Aplicação gravada nas reaberturas cadastradas pelo SGP."""

TAMANHO_MAXIMO_CODIGO_EOL: Final = 15
"""Tamanho máximo dos códigos de DRE e UE."""

MENSAGEM_REABERTURA_EXCLUIDA: Final = "Reabertura excluída com sucesso."
