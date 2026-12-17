"""Rotas HTTP da abrangência do usuário."""

from django.urls import path

from apps.abrangencia.api.views import AnosLetivosAbrangenciaView

urlpatterns = [
    path(
        "anos-letivos",
        AnosLetivosAbrangenciaView.as_view(),
        name="abrangencia-anos-letivos",
    ),
]
