"""Autorização de ações pelo perfil ativo do NOVO-SGP."""

from collections.abc import Callable
from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.core.authentication import UsuarioSGP
from apps.core.permissoes_novosgp import Permissao


def exige_permissao[
    Handler: Callable[..., Any]
](*permissoes: Permissao,) -> Callable[[Handler], Handler]:
    """Exige pelo menos uma das permissões informadas para a operação.

    Args:
        *permissoes: Permissões alternativas para autorizar a operação.

    Returns:
        Decorador que registra as permissões aceitas no método da view.

    Raises:
        ValueError: Quando nenhuma permissão é informada.
    """
    if not permissoes:
        raise ValueError("Informe pelo menos uma permissão.")

    aceitas = frozenset(permissoes)

    def decorar(handler: Handler) -> Handler:
        """Registra as permissões aceitas no método da view.

        Args:
            handler: Método responsável pela operação protegida.

        Returns:
            O próprio método com as permissões registradas.
        """
        handler.permissoes_exigidas = aceitas  # type: ignore[attr-defined]
        return handler

    return decorar


def obter_permissoes_exigidas(handler: object) -> frozenset[Permissao]:
    """Retorna as permissões aceitas pelo método da view.

    Args:
        handler: Método associado à operação da view.

    Returns:
        Permissões declaradas no método ou um conjunto vazio quando
        nenhuma permissão foi registrada.
    """
    permissoes: frozenset[Permissao] = getattr(
        handler, "permissoes_exigidas", frozenset()
    )
    return permissoes


class PermissaoPerfilAtivo(BasePermission):
    """Autoriza a ação com as permissões do perfil ativo."""

    message = "O perfil ativo não tem permissão para esta ação."

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Verifica se o perfil ativo tem permissão para a operação.

        Args:
            request: Requisição com o usuário e o método HTTP.
            view: View que define a operação e as permissões aceitas.

        Returns:
            Se a requisição pode prosseguir segundo as permissões do
            perfil ativo e as regras do método HTTP.
        """
        usuario = request.user
        if not isinstance(usuario, UsuarioSGP) or request.method is None:
            return False

        metodo = request.method.lower()
        if metodo == "options":
            return True

        acao = getattr(view, "action", None) or metodo
        handler = getattr(view, acao, None)
        if acao == "head" and handler is None:
            handler = getattr(view, "get", None)
        if handler is None:
            return True
        return bool(
            usuario.permissoes.intersection(obter_permissoes_exigidas(handler))
        )
