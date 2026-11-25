"""Usuário final da requisição, lido dos headers enviados pelo gateway.

A API Key só identifica o serviço que chamou; quem executou a ação chega
nos headers abaixo e é gravado nas colunas de auditoria.
"""

from rest_framework.request import Request

from apps.core.auditoria import UsuarioAuditoria
from apps.core.excecoes import ErroDominio

HEADER_NOME = "X-Usuario-Nome"
HEADER_RF = "X-Usuario-Rf"

CODIGO_USUARIO_NAO_INFORMADO = "USUARIO_NAO_INFORMADO"
MENSAGEM_USUARIO_NAO_INFORMADO = "Usuário não informado na requisição."


def obter_usuario(request: Request) -> UsuarioAuditoria | None:
    """Lê o usuário final dos headers da requisição.

    Args:
        request: Requisição recebida.

    Returns:
        Usuário da requisição, ou nada quando não há RF no header.
    """
    cabecalhos = request.headers
    rf = cabecalhos.get(HEADER_RF, "").strip()
    if not rf:
        return None
    return UsuarioAuditoria(
        nome=cabecalhos.get(HEADER_NOME, "").strip(), rf=rf
    )


def exigir_usuario(request: Request) -> UsuarioAuditoria:
    """Lê o usuário final e falha quando ele não foi informado.

    Args:
        request: Requisição recebida.

    Returns:
        Usuário da requisição.

    Raises:
        ErroDominio: Quando não há RF no header.
    """
    usuario = obter_usuario(request)
    if usuario is None:
        raise ErroDominio(
            CODIGO_USUARIO_NAO_INFORMADO, MENSAGEM_USUARIO_NAO_INFORMADO
        )
    return usuario
