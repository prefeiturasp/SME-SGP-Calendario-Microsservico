"""Testes do contrato JWT do NOVO-SGP."""

from time import time

import jwt
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.authentication import AutenticacaoBearer, UsuarioSGP
from apps.core.usuario_requisicao import obter_usuario

CHAVE_TESTE = "chave-de-teste-bearer"
EMISSOR_TESTE = "emissor-de-teste"
AUDIENCIA_TESTE = "audiencia-de-teste"


def gerar_token(**claims: object) -> str:
    """Emite um token no formato fornecido pelo legado."""
    dados = {
        "login": "usuario",
        "nome": "Pessoa de Teste",
        "rf": "000123",
        "perfil": "5be1e074-37d6-e911-abd6-f81654fe895d",
        "roles": ["64", "88"],
        "nbf": int(time()) - 10,
        "exp": int(time()) + 300,
        "iss": EMISSOR_TESTE,
        "aud": AUDIENCIA_TESTE,
    }
    return jwt.encode(dados | claims, CHAVE_TESTE, algorithm="HS256")


@override_settings(
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class TestAutenticacaoBearer(SimpleTestCase):
    """Testa a autenticação com tokens do NOVO-SGP."""

    def requisicao(self, token: str) -> Request:
        """Cria uma requisição com auditoria."""
        return Request(
            APIRequestFactory().get(
                "/",
                HTTP_AUTHORIZATION=f"Bearer {token}",
                HTTP_X_USUARIO_RF="999",
            ),
            authenticators=[AutenticacaoBearer()],
        )

    def test_le_rf_e_permissoes_do_token(self) -> None:
        """Usa as roles do token."""
        request = self.requisicao(gerar_token())
        usuario = obter_usuario(request)
        usuario_sgp = request.user
        assert isinstance(usuario_sgp, UsuarioSGP)
        self.assertEqual(usuario_sgp.permissoes, {"64", "88"})
        self.assertIsNotNone(usuario)
        assert usuario is not None
        self.assertEqual(usuario.rf, "000123")

    @override_settings(BEARER_TOKEN_ALGORITHMS=["HS512"])
    def test_recusa_algoritmo_fora_da_configuracao(self) -> None:
        """Recusa hash divergente do permitido."""
        with self.assertRaises(AuthenticationFailed):
            AutenticacaoBearer().authenticate(self.requisicao(gerar_token()))

    def test_recusa_claims_invalidas(self) -> None:
        """Recusa perfil, roles, validade, emissor e audiência inválidos."""
        for claims in (
            {"perfil": "invalido"},
            {"roles": "64"},
            {"roles": [64]},
            {"exp": 1},
            {"nbf": int(time()) + 60},
            {"iss": "outro"},
            {"aud": "outra"},
        ):
            with (
                self.subTest(claims=claims),
                self.assertRaises(AuthenticationFailed),
            ):
                AutenticacaoBearer().authenticate(
                    self.requisicao(gerar_token(**claims))
                )
