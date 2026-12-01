"""Rotas do app calendario, sem prefixo global (vem de config/urls.py)."""

from django.urls import path

from apps.calendario.api.views import (
    FeriadoCalendarioDetalheView,
    FeriadoCalendarioExclusaoLoteView,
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
        "tipos-feriado/exclusao-lote",
        FeriadoCalendarioExclusaoLoteView.as_view(),
        name="tipo-feriado-exclusao-lote",
    ),
    path(
        "tipos-feriado/<uuid:codigo_uuid>",
        FeriadoCalendarioDetalheView.as_view(),
        name="tipo-feriado-detalhe",
    ),
]
