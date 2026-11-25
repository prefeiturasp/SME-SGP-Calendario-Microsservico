"""Rotas do app eventos, sem prefixo global (vem de config/urls.py)."""

from django.urls import URLPattern, path

from apps.eventos.api.views import (
    TiposDeEventoExcluirView,
    TiposDeEventoListaView,
    TiposDeEventoView,
)

urlpatterns: list[URLPattern] = [
    path(
        "tipos-de-evento/",
        TiposDeEventoView.as_view(),
        name="tipos-de-evento",
    ),
    path(
        "tipos-de-evento/listar/",
        TiposDeEventoListaView.as_view(),
        name="tipos-de-evento-lista",
    ),
    path(
        "tipos-de-evento/excluir/",
        TiposDeEventoExcluirView.as_view(),
        name="tipos-de-evento-excluir",
    ),
]
