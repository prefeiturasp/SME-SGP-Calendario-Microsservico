"""Códigos e mensagens da abrangência do usuário."""

from enum import IntEnum


class TipoNivelAcesso(IntEnum):
    """Nível de acesso do perfil: SME, DRE ou UE."""

    SME = 1
    DRE = 2
    UE = 3


CODIGO_FORA_DA_ABRANGENCIA = "PERMISSION_DENIED"
MENSAGEM_FORA_DA_ABRANGENCIA = (
    "O seu perfil de usuário não permite esta operação neste evento."
)
