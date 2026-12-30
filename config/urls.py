"""Rotas raiz do SME-SGP-Calendario-Microsservico."""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

urlpatterns = [
    path("api/v1/", include("apps.core.api.urls")),
    path("api/v1/abrangencia/", include("apps.abrangencia.api.urls")),
    path("api/v1/calendarios/", include("apps.calendario.api.urls")),
    path("api/v1/bimestres/", include("apps.calendario.api.urls_bimestres")),
    path("api/v1/", include("apps.fechamento.api.urls")),
    path("api/v1/eventos/", include("apps.eventos.api.urls")),
    path(
        "api/v1/schema/",
        SpectacularAPIView.as_view(
            authentication_classes=[],
            permission_classes=[AllowAny],
        ),
        name="schema",
    ),
    path(
        "api/v1/docs/",
        SpectacularSwaggerView.as_view(
            url_name="schema",
            authentication_classes=[],
            permission_classes=[AllowAny],
        ),
        name="swagger-ui",
    ),
]
