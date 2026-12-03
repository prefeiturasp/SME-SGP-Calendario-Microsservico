"""Testes da configuração de proteção das rotas."""

from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase
from django.urls import path, resolve
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.core.api.views import ViewAutenticadaComPermissao
from apps.core.authentication import AutenticacaoApiKey
from apps.core.middleware import (
    VerificarProtecaoDaApiMiddleware,
    verificar_protecao_da_api,
)
from apps.core.permissoes import exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.usuario_requisicao import exigir_usuario


class RotaSemProtecao(APIView):
    """Representa uma rota publica."""

    authentication_classes = []
    permission_classes = [AllowAny]


class NovaConsulta(ViewAutenticadaComPermissao):
    """Declara a permissão diretamente no método."""

    @exige_permissao(Permissao.PERIODO_ESCOLAR_CONSULTA)
    def get(self, request: Request) -> Response:
        """Retorna uma resposta vazia."""
        return Response()


class Integracao(APIView):
    """Representa uma operação entre serviços."""

    authentication_classes = [AutenticacaoApiKey]
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        """Retorna os dados de auditoria da integração."""
        usuario = exigir_usuario(request)
        return Response({"nome": usuario.nome, "rf": usuario.rf})


urlpatterns = [
    path("api/v1/rota-aberta/", RotaSemProtecao.as_view(), name="rota-aberta"),
    path(
        "api/v1/nova-consulta/", NovaConsulta.as_view(), name="nova-consulta"
    ),
    path(
        "api/v1/consulta-sem-permissao/",
        NovaConsulta.as_view(permission_classes=[IsAuthenticated]),
        name="consulta-sem-permissao",
    ),
    path("api/v1/integracao/", Integracao.as_view(), name="integracao"),
    path(
        "api/v1/integracao-sem-permissao/",
        Integracao.as_view(permission_classes=[AllowAny]),
        name="integracao-sem-permissao",
    ),
]


class TestProtecaoDaApi(SimpleTestCase):
    """Testa a configuração das rotas e na requisição."""

    def test_check_valida_protecao_sem_lista_de_cruds(self) -> None:
        """Aceita a herança e detecta quando a proteção é removida."""
        with self.settings(ROOT_URLCONF=__name__):
            erros = verificar_protecao_da_api()
        self.assertEqual(
            [erro.msg for erro in erros],
            [
                "Rota sem proteção válida: api/v1/rota-aberta/",
                "Rota sem proteção válida: api/v1/consulta-sem-permissao/",
                "Rota sem proteção válida: api/v1/integracao/",
                "Rota sem proteção válida: api/v1/integracao-sem-permissao/",
            ],
        )

    def test_integracao_exige_excecao_nominal_e_api_key(self) -> None:
        """Aceita a integração declarada e usa o usuário de sistema."""
        rotas = frozenset({"integracao", "integracao-sem-permissao"})
        with (
            self.settings(ROOT_URLCONF=__name__, API_KEY="chave-de-teste"),
            patch("apps.core.middleware.ROTAS_INTEGRACAO", rotas),
        ):
            erros = verificar_protecao_da_api()
            caminhos = [erro.msg.rsplit(": ", 1)[-1] for erro in erros]
            self.assertNotIn("api/v1/integracao/", caminhos)
            self.assertIn("api/v1/integracao-sem-permissao/", caminhos)
            cliente = APIClient()
            self.assertEqual(
                cliente.get("/api/v1/integracao/").status_code, 401
            )
            resposta = cliente.get(
                "/api/v1/integracao/",
                HTTP_X_API_KEY="chave-de-teste",
                HTTP_X_USUARIO_NOME="Nome informado pelo cliente",
                HTTP_X_USUARIO_RF="123",
            )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"nome": "Sistema", "rf": "0"})

    def test_middleware_bloqueia_rota_aberta(self) -> None:
        """Rejeita rota desprotegida antes de executar a view."""
        request = RequestFactory().get("/api/v1/rota-aberta/")
        rota = resolve(request.path_info, urlconf=__name__)
        request.resolver_match = rota
        middleware = VerificarProtecaoDaApiMiddleware(
            lambda request: HttpResponse()
        )
        with self.assertLogs("apps.core.middleware", level="ERROR"):
            resposta = middleware.process_view(request, rota.func, (), {})
        assert resposta is not None
        self.assertEqual(resposta.status_code, 500)
