"""Rotas HTTP da abrangência do usuário."""

from django.urls import path

from apps.abrangencia.api.views import (
    AnosLetivosAbrangenciaView,
    CalendariosAbrangenciaView,
    DresAbrangenciaView,
    UesAbrangenciaView,
)

urlpatterns = [
    path(
        "anos-letivos",
        AnosLetivosAbrangenciaView.as_view(),
        name="abrangencia-anos-letivos",
    ),
    path(
        "calendarios",
        CalendariosAbrangenciaView.as_view(),
        name="abrangencia-calendarios",
    ),
    path(
        "dres",
        DresAbrangenciaView.as_view(),
        name="abrangencia-dres",
    ),
    path(
        "dres/<str:codigo_dre>/ues",
        UesAbrangenciaView.as_view(),
        name="abrangencia-ues",
    ),
]
