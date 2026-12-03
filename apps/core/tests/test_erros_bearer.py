"""Contrato HTTP para falhas de autenticação e permissão Bearer."""

from django.test import SimpleTestCase, override_settings
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from apps.core.authentication import AutenticacaoBearer
from apps.core.permissoes import PermissaoPerfilAtivo, exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)


class ConsultaProtegida(APIView):
    """Expõe uma ação de leitura para verificar o contrato HTTP."""

    authentication_classes = [AutenticacaoBearer]
    permission_classes = [PermissaoPerfilAtivo]

    @exige_permissao(
        Permissao.TIPO_CALENDARIO_ESCOLAR_CONSULTA,
        Permissao.EVENTO_CONSULTA,
    )
    def get(self, request: Request) -> Response:
        """Retorna sucesso para uma das permissões aceitas."""
        return Response({"resultado": "ok"})


@override_settings(
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class TestErrosBearer(SimpleTestCase):
    """Verifica o envelope já fornecido pelo handler global."""

    def test_sem_bearer_recebe_401(self) -> None:
        """Informa o tipo de autenticação Bearer."""
        resposta = ConsultaProtegida.as_view()(APIRequestFactory().get("/"))
        self.assertEqual(resposta.status_code, 401)
        self.assertEqual(resposta["WWW-Authenticate"], "Bearer")
        self.assertEqual(resposta.data["codigo"], "NOT_AUTHENTICATED")
        self.assertTrue(resposta.data["mensagens"])

    def test_troca_de_perfil_reavalia_permissoes(self) -> None:
        """Permite uma alternativa e recusa a sessão seguinte sem a ação."""
        fabrica = APIRequestFactory()
        view = ConsultaProtegida.as_view()
        consulta = view(
            fabrica.get(
                "/", HTTP_AUTHORIZATION=f"Bearer {gerar_token(roles=['88'])}"
            )
        )
        novo_perfil = gerar_token(
            perfil="20eda775-74c9-4d42-8ed8-a3a0d19645da", roles=["1"]
        )
        negada = view(
            fabrica.get("/", HTTP_AUTHORIZATION=f"Bearer {novo_perfil}")
        )
        self.assertEqual(consulta.status_code, 200)
        self.assertEqual(negada.status_code, 403)
        self.assertEqual(negada.data["codigo"], "PERMISSION_DENIED")
