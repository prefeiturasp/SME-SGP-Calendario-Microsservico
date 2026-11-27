"""Funções padronizadas de respostas de erro para a API."""

from rest_framework import status
from rest_framework.response import Response


def erro(
    mensagem: str, http_status: int = status.HTTP_400_BAD_REQUEST
) -> Response:
    """Constrói uma resposta de erro padrão."""
    return Response({"mensagem": mensagem}, status=http_status)
