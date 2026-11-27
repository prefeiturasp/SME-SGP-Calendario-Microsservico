"""Rotas do app calendario, sem prefixo global (vem de config/urls.py)."""

from django.urls import path

from apps.calendario.api.views import (
    ModalidadesView,
    TipoCalendarioDetalheView,
    TiposCalendarioExcluirView,
    TiposCalendarioView,
)

urlpatterns = [
    path(
        "tipos",
        TiposCalendarioView.as_view(),
        name="tipo-calendario-lista",
    ),
    path(
        "tipos/excluir",
        TiposCalendarioExcluirView.as_view(),
        name="tipo-calendario-excluir",
    ),
    path(
        "tipos/<uuid:codigo_uuid>",
        TipoCalendarioDetalheView.as_view(),
        name="tipo-calendario-detalhe",
    ),
    path(
        "modalidades",
        ModalidadesView.as_view(),
        name="modalidade-lista",
    ),
]
