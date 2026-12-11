"""Rotas do app fechamento, sem prefixo global (vem de config/urls.py)."""

from django.urls import URLPattern, path

from apps.fechamento.api.views import (
    PeriodosFechamentosAberturasView,
    ReaberturaDetalheView,
    ReaberturasView,
)

urlpatterns: list[URLPattern] = [
    path(
        "periodos/fechamentos/aberturas",
        PeriodosFechamentosAberturasView.as_view(),
        name="periodos-fechamentos-aberturas",
    ),
    path(
        "reaberturas/",
        ReaberturasView.as_view(),
        name="reaberturas-lista",
    ),
    path(
        "reaberturas/<uuid:codigo_uuid>/",
        ReaberturaDetalheView.as_view(),
        name="reaberturas-detalhe",
    ),
]
