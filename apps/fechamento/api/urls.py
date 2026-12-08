"""Rotas do app fechamento, sem prefixo global (vem de config/urls.py)."""

from django.urls import URLPattern, path

from apps.fechamento.api.views import ReaberturaDetalheView, ReaberturasView

urlpatterns: list[URLPattern] = [
    path("", ReaberturasView.as_view(), name="reaberturas-lista"),
    path(
        "<uuid:codigo_uuid>/",
        ReaberturaDetalheView.as_view(),
        name="reaberturas-detalhe",
    ),
]
