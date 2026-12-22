"""Abrangência do usuário que faz a requisição de eventos."""

from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.authentication import UsuarioSGP


def abrangencia_do_usuario(usuario: object) -> AbrangenciaVigente:
    """Obtém as DREs e UEs do perfil ativo do usuário.

    Args:
        usuario: Usuário autenticado na requisição.

    Returns:
        Abrangência do perfil ativo, ou a de nível SME para a chamada de
        serviço.

    Raises:
        ErroDominio: Quando o usuário não tem o perfil ou o MS-Abrangência
            não responde.
    """
    abrangencia = getattr(usuario, "abrangencia", None)
    if isinstance(abrangencia, AbrangenciaVigente):
        return abrangencia
    if isinstance(usuario, UsuarioSGP):
        return ServicoAbrangencia().obter_vigente(
            usuario.login, usuario.perfil
        )
    return ABRANGENCIA_SME
