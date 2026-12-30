"""Códigos de domínio da reabertura de fechamento."""

from enum import IntEnum, StrEnum
from typing import Final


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


APLICACAO_SGP: Final = 1
"""Aplicação gravada nas reaberturas cadastradas pelo SGP."""

TAMANHO_MAXIMO_CODIGO_EOL: Final = 15
"""Tamanho máximo dos códigos de DRE e UE."""
