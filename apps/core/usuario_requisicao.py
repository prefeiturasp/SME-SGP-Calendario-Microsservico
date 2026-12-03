"""Nome e RF do usuário para auditoria."""

from rest_framework.request import Request

from apps.core.auditoria import UsuarioAuditoria
from apps.core.authentication import UsuarioSGP
from apps.core.excecoes import ErroDominio

HEADER_NOME = "X-Usuario-Nome"
HEADER_RF = "X-Usuario-Rf"

CODIGO_USUARIO_NAO_INFORMADO = "USUARIO_NAO_INFORMADO"
MENSAGEM_USUARIO_NAO_INFORMADO = "Usuário não informado na requisição."


def obter_usuario(request: Request) -> UsuarioAuditoria | None:
    """Obtém os dados do usuário autenticado.

    Returns:
        Dados para auditoria, ou None se nenhum usuário for informado.
    """
    if isinstance(request.user, UsuarioSGP):
        return request.user.auditoria
    cabecalhos = request.headers
    rf = cabecalhos.get(HEADER_RF, "").strip()
    if not rf:
        return None
    return UsuarioAuditoria(
        nome=cabecalhos.get(HEADER_NOME, "").strip(), rf=rf
    )


def exigir_usuario(request: Request) -> UsuarioAuditoria:
    """Obtém o usuário onde se exige auditoria.

    Raises:
        ErroDominio: Quando nenhum usuário foi informado.
    """
    usuario = obter_usuario(request)
    if usuario is None:
        raise ErroDominio(
            CODIGO_USUARIO_NAO_INFORMADO, MENSAGEM_USUARIO_NAO_INFORMADO
        )
    return usuario
