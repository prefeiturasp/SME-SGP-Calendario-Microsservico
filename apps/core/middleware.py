"""Verificação de autenticação e permissões nas rotas da API."""

import logging
from collections.abc import Callable
from typing import Any

from django.core.checks import Error, Tags, register
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import URLResolver, get_resolver
from rest_framework.permissions import IsAuthenticated

from apps.core.api.excecoes import montar_corpo_erro
from apps.core.api.views import ViewAutenticada, ViewAutenticadaComPermissao
from apps.core.authentication import (
    AutenticacaoApiKey,
    AutenticacaoApiKeyEBearer,
    AutenticacaoBearer,
)
from apps.core.permissoes import (
    PermissaoPerfilAtivo,
    obter_permissoes_exigidas,
)

logger = logging.getLogger(__name__)

ROTAS_PUBLICAS = frozenset({"health-check", "schema", "swagger-ui"})
ROTAS_INTEGRACAO: frozenset[str] = frozenset()


def _protecao_valida(nome: str, callback: Callable[..., Any]) -> bool:
    """Verifica se a rota tem a proteção exigida pela API.

    Args:
        nome: Nome qualificado da rota, incluindo o namespace.
        callback: View associada à rota, com sua configuração efetiva.

    Returns:
        Se a rota é pública ou atende às exigências da sua categoria.
    """
    if nome in ROTAS_PUBLICAS:
        return True

    view = getattr(callback, "cls", None)
    if view is None:
        return False

    opcoes = getattr(callback, "initkwargs", {})
    autenticadores = tuple(
        opcoes.get(
            "authentication_classes",
            getattr(view, "authentication_classes", ()),
        )
    )
    permissoes = opcoes.get(
        "permission_classes", getattr(view, "permission_classes", ())
    )
    if nome in ROTAS_INTEGRACAO:
        return (
            autenticadores == (AutenticacaoApiKey,)
            and IsAuthenticated in permissoes
        )
    if autenticadores not in (
        (AutenticacaoBearer,),
        (AutenticacaoApiKeyEBearer,),
    ):
        return False
    if issubclass(view, ViewAutenticada) and not issubclass(
        view, ViewAutenticadaComPermissao
    ):
        return IsAuthenticated in permissoes
    if PermissaoPerfilAtivo not in permissoes:
        return False

    acoes = getattr(callback, "actions", None)
    handlers = (
        acoes.values()
        if acoes
        else (
            metodo
            for metodo in view.http_method_names
            if metodo != "options" and hasattr(view, metodo)
        )
    )
    return all(
        obter_permissoes_exigidas(getattr(view, handler, None))
        for handler in handlers
    )


class VerificarProtecaoDaApiMiddleware:
    """Bloqueia rotas de API com proteção incompleta."""

    def __init__(
        self, get_response: Callable[[HttpRequest], HttpResponse]
    ) -> None:
        """Configura o encaminhamento de requisições.

        Args:
            get_response: Componente que recebe a requisição após este
                middleware.
        """
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        """Encaminha a requisição na cadeia.

        Args:
            request: Requisição HTTP recebida pelo middleware.

        Returns:
            Resposta produzida pelo restante da cadeia.
        """
        return self.get_response(request)

    def process_view(
        self,
        request: HttpRequest,
        view_func: Callable[..., Any],
        _view_args: tuple[Any, ...],
        _view_kwargs: dict[str, Any],
    ) -> HttpResponse | None:
        """Bloqueia requisições para rotas da API com proteção inválida.

        Args:
            request: Requisição com o caminho e a resolução da rota.
            view_func: View selecionada pelo resolvedor de URLs.
            _view_args: Argumentos posicionais extraídos da URL.
            _view_kwargs: Argumentos nomeados extraídos da URL.

        Returns:
            Resposta de erro HTTP 500 se a proteção for inválida ou
            None para permitir que o Django prossiga.
        """
        if not request.path_info.startswith("/api/v1/"):
            return None
        resolucao = request.resolver_match
        nome = resolucao.view_name if resolucao else ""
        if _protecao_valida(nome, view_func):
            return None
        logger.error("Rota da API com proteção inválida: %s", nome)
        return JsonResponse(
            montar_corpo_erro("ERRO_INTERNO", "Erro interno da API."),
            status=500,
        )


def _verificar_resolver(
    resolver: URLResolver, prefixo: str = "", namespace: str = ""
) -> list[Error]:
    """Lista as rotas da API com proteção inválida no resolvedor.

    Args:
        resolver: Resolvedor que contém as rotas a verificar.
        prefixo: Caminho acumulado dos resolvedores superiores.
        namespace: Namespace acumulado dos resolvedores superiores.

    Returns:
        Erros de configuração das rotas da API encontradas.
    """
    erros = []
    for rota in resolver.url_patterns:
        caminho = prefixo + str(rota.pattern)
        if isinstance(rota, URLResolver):
            subnamespace = namespace
            if rota.namespace:
                subnamespace += f"{rota.namespace}:"
            erros.extend(_verificar_resolver(rota, caminho, subnamespace))
        elif caminho.startswith("api/v1/") and not _protecao_valida(
            namespace + (rota.name or ""), rota.callback
        ):
            erros.append(
                Error(
                    f"Rota sem proteção válida: {caminho}",
                    id="core.E001",
                )
            )
    return erros


@register(Tags.urls)
def verificar_protecao_da_api(**kwargs: Any) -> list[Error]:
    """Lista as rotas da API com autenticação ou permissão incorreta.

    Args:
        **kwargs: Argumentos fornecidos pelo sistema de checks do Django.

    Returns:
        Erros de configuração das rotas da API. Retorna uma lista vazia
        quando todas as rotas verificadas têm proteção válida.
    """
    return _verificar_resolver(get_resolver())
