"""Testes da política CORS da API."""

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient


@override_settings(
    CORS_ALLOWED_ORIGINS=["http://localhost:3000"],
    CORS_ALLOW_CREDENTIALS=True,
)
class CorsTest(SimpleTestCase):
    """Valida chamadas do microfrontend a partir de outra origem."""

    def setUp(self) -> None:
        """Prepara o cliente e a rota pública usada na verificação."""
        self.cliente = APIClient()
        self.url = reverse("health-check")

    def test_preflight_permite_origem_e_header_api_key(self) -> None:
        """Responde ao preflight com origem, credenciais e headers."""
        resposta = self.cliente.options(
            self.url,
            HTTP_ORIGIN="http://localhost:3000",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="x-api-key,content-type",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta["Access-Control-Allow-Origin"],
            "http://localhost:3000",
        )
        self.assertEqual(resposta["Access-Control-Allow-Credentials"], "true")
        headers_permitidos = resposta["Access-Control-Allow-Headers"].lower()
        self.assertIn("x-api-key", headers_permitidos)
        self.assertIn("content-type", headers_permitidos)

    def test_preflight_bimestres_permite_bearer_e_gravacao(self) -> None:
        """Libera GET, POST e PUT com Authorization na rota real."""
        for metodo in ("GET", "POST", "PUT"):
            with self.subTest(metodo=metodo):
                resposta = self.cliente.options(
                    "/api/v1/bimestres/calendarios/"
                    "16006000-0000-4000-8000-000000000001",
                    HTTP_ORIGIN="http://localhost:3000",
                    HTTP_ACCESS_CONTROL_REQUEST_METHOD=metodo,
                    HTTP_ACCESS_CONTROL_REQUEST_HEADERS=(
                        "authorization,content-type"
                    ),
                )
                self.assertEqual(resposta.status_code, 200)
                self.assertEqual(
                    resposta["Access-Control-Allow-Origin"],
                    "http://localhost:3000",
                )
                self.assertIn(
                    "authorization",
                    resposta["Access-Control-Allow-Headers"].lower(),
                )
                self.assertIn(metodo, resposta["Access-Control-Allow-Methods"])

    def test_requisicao_inclui_origem_permitida(self) -> None:
        """Inclui o header CORS na resposta normal da API."""
        resposta = self.cliente.get(
            self.url,
            HTTP_ORIGIN="http://localhost:3000",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta["Access-Control-Allow-Origin"],
            "http://localhost:3000",
        )

    def test_nao_permite_origem_desconhecida(self) -> None:
        """Não libera CORS para uma origem fora da configuração."""
        resposta = self.cliente.get(
            self.url,
            HTTP_ORIGIN="https://origem-nao-permitida.example",
        )

        self.assertNotIn("Access-Control-Allow-Origin", resposta)
