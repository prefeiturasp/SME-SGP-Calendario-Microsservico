"""Rotas do app calendario, sem prefixo global (vem de config/urls.py)."""

from django.urls import path

from apps.calendario.api.views import (
    DiasLetivosView,
    FeriadoCalendarioDetalheView,
    FeriadoCalendarioExcluirView,
    FeriadoCalendarioListaView,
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
        "tipos/<uuid:codigo_uuid>/dias-letivos",
        DiasLetivosView.as_view(),
        name="tipo-calendario-dias-letivos",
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
    path(
        "tipos-feriado",
        FeriadoCalendarioListaView.as_view(),
        name="tipo-feriado-lista",
    ),
    path(
        "tipos-feriado/excluir",
        FeriadoCalendarioExcluirView.as_view(),
        name="tipo-feriado-excluir",
    ),
    path(
        "tipos-feriado/<uuid:codigo_uuid>",
        FeriadoCalendarioDetalheView.as_view(),
        name="tipo-feriado-detalhe",
    ),
]
