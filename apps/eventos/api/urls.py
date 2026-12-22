"""Rotas do app eventos, sem prefixo global (vem de config/urls.py)."""

from django.urls import URLPattern, path

from apps.eventos.api.views import (
    EventoDetalheView,
    EventoListaView,
    TipoEventoDetalheView,
    TiposDeEventoExcluirView,
    TiposDeEventoView,
    TiposDoMesView,
)

urlpatterns: list[URLPattern] = [
    path("", EventoListaView.as_view(), name="eventos-lista"),
    path(
        "meses/<int:mes>/tipos/",
        TiposDoMesView.as_view(),
        name="eventos-tipos-do-mes",
    ),
    path(
        "<uuid:codigo_uuid>/",
        EventoDetalheView.as_view(),
        name="eventos-detalhe",
    ),
    path(
        "tipos-de-evento/",
        TiposDeEventoView.as_view(),
        name="tipos-de-evento",
    ),
    path(
        "tipos-de-evento/excluir/",
        TiposDeEventoExcluirView.as_view(),
        name="tipos-de-evento-excluir",
    ),
    path(
        "tipos-de-evento/<str:codigo_uuid>/",
        TipoEventoDetalheView.as_view(),
        name="tipos-de-evento-detalhe",
    ),
]
