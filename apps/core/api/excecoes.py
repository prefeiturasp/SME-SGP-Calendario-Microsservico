"""Tratamento padronizado das exceções da API."""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.core.excecoes import NegocioError


def montar_corpo_erro(
    codigo: str,
    mensagens: str | list[str],
) -> dict[str, object]:
    """Monta o corpo das respostas de erro da API.

    Args:
        codigo: Código do erro, em maiúsculas.
        mensagens: Uma mensagem ou a lista de mensagens do erro.

    Returns:
        Dicionário com ``codigo`` e a lista ``mensagens``.
    """
    if isinstance(mensagens, str):
        mensagens = [mensagens]
    return {"codigo": codigo, "mensagens": list(mensagens)}


def _achatar_mensagens(detalhe: object) -> list[str]:
    """Converte o ``detail`` do DRF numa lista de mensagens.

    Args:
        detalhe: Texto, lista ou dicionário de erros do DRF.

    Returns:
        Mensagens na ordem em que aparecem.
    """
    if isinstance(detalhe, Mapping):
        detalhe = list(detalhe.values())
    if isinstance(detalhe, list):
        return [
            mensagem
            for item in detalhe
            for mensagem in _achatar_mensagens(item)
        ]
    return [str(detalhe)]


def tratar_excecao(
    exc: Exception,
    context: dict[str, Any],
) -> Response | None:
    """Converte as exceções da API no corpo de erro padronizado.

    Args:
        exc: Exceção lançada durante a requisição.
        context: Contexto da view, repassado pelo DRF.

    Returns:
        Resposta com o corpo padronizado, ou None para erros não
        tratados.
    """
    if isinstance(exc, NegocioError):
        return Response(
            montar_corpo_erro(exc.codigo, exc.mensagem),
            status=exc.status_code,
        )

    resposta = exception_handler(exc, context)
    if resposta is None:
        return None

    codigo_padrao = HTTPStatus(resposta.status_code).name
    codigo = str(getattr(exc, "default_code", codigo_padrao)).upper()
    resposta.data = montar_corpo_erro(
        codigo, _achatar_mensagens(resposta.data)
    )
    return resposta
