"""Rotas do app eventos, sem prefixo global (vem de config/urls.py)."""

from django.urls import URLPattern, path

from apps.eventos.api.views import EventoDetalheView, EventoListaView

urlpatterns: list[URLPattern] = [
    path("", EventoListaView.as_view(), name="eventos-lista"),
    path(
        "<int:evento_id>/",
        EventoDetalheView.as_view(),
        name="eventos-detalhe",
    ),
]
