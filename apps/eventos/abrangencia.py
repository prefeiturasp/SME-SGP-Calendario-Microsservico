"""Abrangência do usuário que faz a requisição de eventos."""

from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)


def abrangencia_do_usuario(usuario: object) -> AbrangenciaVigente:
    """Obtém as DREs e UEs que o perfil ativo do usuário alcança.

    Enquanto o usuário não traz a própria abrangência, vale a abrangência
    de nível SME, que permite ver e alterar registros de qualquer DRE e UE.

    Args:
        usuario: Usuário autenticado na requisição.

    Returns:
        Abrangência do usuário, ou a de nível SME quando ele não a informa.
    """
    abrangencia = getattr(usuario, "abrangencia", None)
    if isinstance(abrangencia, AbrangenciaVigente):
        return abrangencia
    return ABRANGENCIA_SME
