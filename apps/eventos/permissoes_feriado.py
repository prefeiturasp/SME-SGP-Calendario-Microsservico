"""Autorização específica da inclusão manual de feriados pela SME."""

from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_FORA_DA_ABRANGENCIA,
)
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.authentication import UsuarioSGP
from apps.core.excecoes import ErroDominio


def abrangencia_para_inclusao_feriado(usuario: object) -> AbrangenciaVigente:
    """Confirma o nível SME para a inclusão manual de feriado.

    Usa a abrangência do contexto autenticado. Na ausência dela, consulta
    o serviço de abrangência com o login e o perfil do usuário SGP.

    Args:
        usuario: Usuário autenticado na requisição.

    Returns:
        Abrangência de nível SME confirmada para o usuário.

    Raises:
        ErroDominio: Quando o usuário não tem nível SME ou a consulta de
            abrangência falha.
    """
    abrangencia = getattr(usuario, "abrangencia", None)
    if not isinstance(abrangencia, AbrangenciaVigente):
        if not isinstance(usuario, UsuarioSGP):
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_FORA_DA_ABRANGENCIA
            )
        abrangencia = ServicoAbrangencia().obter_vigente(
            usuario.login, usuario.perfil
        )
    abrangencia.conferir_escrita(None, None)
    return abrangencia
