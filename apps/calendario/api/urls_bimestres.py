"""Rotas da API de bimestres."""

from django.urls import path

from apps.calendario.api.bimestres import BimestresView

urlpatterns = [
    path(
        "calendarios/<uuid:tipo_calendario_uuid>",
        BimestresView.as_view(),
        name="bimestres-calendario",
    ),
]
