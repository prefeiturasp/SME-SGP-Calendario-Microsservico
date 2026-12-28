"""Códigos e mensagens da abrangência do usuário."""

from enum import IntEnum

from apps.core.constants import (
    PERFIL_AD,
    PERFIL_ADMIN_UE,
    PERFIL_CP,
    PERFIL_DIRETOR,
)


class TipoNivelAcesso(IntEnum):
    """Nível de acesso do perfil: SME, DRE ou UE."""

    SME = 1
    DRE = 2
    UE = 3


CODIGO_FORA_DA_ABRANGENCIA = "PERMISSION_DENIED"
MENSAGEM_FORA_DA_ABRANGENCIA = (
    "O seu perfil de usuário não permite esta operação neste evento."
)
MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA = (
    "O seu perfil de usuário não permite esta operação neste calendário."
)

CODIGO_ABRANGENCIA_INDISPONIVEL = "ABRANGENCIA_INDISPONIVEL"
MENSAGEM_ABRANGENCIA_INDISPONIVEL = (
    "Não foi possível confirmar a abrangência do usuário. "
    "Tente novamente em instantes."
)

MENSAGEM_NIVEL_DRE_EXIGE_UE = (
    "O seu perfil de usuário só permite esta operação em eventos das "
    "suas UEs. Informe a UE."
)

PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE = frozenset(
    {PERFIL_DIRETOR, PERFIL_AD, PERFIL_CP, PERFIL_ADMIN_UE}
)
