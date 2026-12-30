"""Identificação e perfil selecionado do usuário da requisição."""

from rest_framework.request import Request

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.authentication import UsuarioServico, UsuarioSGP
from apps.core.excecoes import ErroDominio, NegocioError

CODIGO_USUARIO_NAO_INFORMADO = "USUARIO_NAO_INFORMADO"
MENSAGEM_USUARIO_NAO_INFORMADO = "Usuário não informado na requisição."


def obter_usuario(request: Request) -> UsuarioAuditoria | None:
    """Obtém nome e RF para auditoria.

    Usa o usuário do token ou o usuário de sistema nas integrações
    autenticadas por API Key.

    Returns:
        Dados para auditoria, ou None se a requisição não foi autenticada.
    """
    if isinstance(request.user, UsuarioSGP):
        return UsuarioAuditoria(
            nome=request.user.auditoria.nome,
            rf=request.user.auditoria.rf,
            perfil=request.user.perfil,
        )
    if isinstance(request.user, UsuarioServico):
        return SISTEMA
    return None


def exigir_usuario(request: Request) -> UsuarioAuditoria:
    """Obtém o usuário para uma operação que exige auditoria.

    Raises:
        ErroDominio: Quando nenhum usuário foi informado.
        NegocioError: Quando o nome ou o RF excede o limite de gravação.
    """
    usuario = obter_usuario(request)
    if usuario is None:
        raise ErroDominio(
            CODIGO_USUARIO_NAO_INFORMADO, MENSAGEM_USUARIO_NAO_INFORMADO
        )
    if len(usuario.nome) > 200 or len(usuario.rf) > 100:
        raise NegocioError(
            "Nome ou RF do usuário excedem o tamanho permitido.",
            "USUARIO_AUDITORIA_INVALIDO",
        )
    return usuario
