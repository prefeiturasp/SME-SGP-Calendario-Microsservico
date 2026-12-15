"""Testes do contrato JWT do NOVO-SGP."""

from time import time
from typing import cast
from uuid import UUID

import jwt
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.authentication import (
    AutenticacaoApiKeyEBearer,
    AutenticacaoBearer,
    UsuarioSGP,
)
from apps.core.excecoes import NegocioError
from apps.core.usuario_requisicao import exigir_usuario, obter_usuario

CHAVE_TESTE = "chave-de-teste-bearer"
EMISSOR_TESTE = "emissor-de-teste"
AUDIENCIA_TESTE = "audiencia-de-teste"


def gerar_token(**claims: object) -> str:
    """Emite um token no formato fornecido pelo legado."""
    omitir = cast(tuple[str, ...], claims.pop("omitir", ()))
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
    payload = dados | claims
    for campo in omitir:
        del payload[campo]
    return jwt.encode(payload, CHAVE_TESTE, algorithm="HS256")


@override_settings(
    API_KEY="chave-api-teste",
    API_KEY_HEADER="X-API-Key",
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
        self.assertEqual(
            usuario.perfil,
            UUID("5be1e074-37d6-e911-abd6-f81654fe895d"),
        )

    def test_exigir_usuario_disponibiliza_o_perfil(self) -> None:
        """Leva o perfil autenticado aos fluxos que exigem auditoria."""
        usuario = exigir_usuario(self.requisicao(gerar_token()))

        self.assertEqual(
            usuario.perfil,
            UUID("5be1e074-37d6-e911-abd6-f81654fe895d"),
        )

    def test_autenticacao_composta_exige_e_retorna_o_usuario(self) -> None:
        """A API Key autoriza o serviço e o Bearer identifica o autor."""
        fabrica = APIRequestFactory()
        autenticador = AutenticacaoApiKeyEBearer()
        request = Request(
            fabrica.get(
                "/",
                HTTP_X_API_KEY="chave-api-teste",
                HTTP_AUTHORIZATION=f"Bearer {gerar_token(roles=['72'])}",
            )
        )

        usuario, credencial = autenticador.authenticate(request)

        self.assertIsInstance(usuario, UsuarioSGP)
        self.assertEqual(usuario.permissoes, {"72"})
        self.assertIsNone(credencial)
        self.assertEqual(
            autenticador.authenticate_header(request), "X-API-Key, Bearer"
        )

    def test_autenticacao_composta_recusa_uma_credencial_ausente(self) -> None:
        """Nenhuma das duas credenciais pode ser omitida."""
        fabrica = APIRequestFactory()
        requisicoes = (
            Request(
                fabrica.get("/", HTTP_AUTHORIZATION=f"Bearer {gerar_token()}")
            ),
            Request(fabrica.get("/", HTTP_X_API_KEY="chave-api-teste")),
        )
        for request in requisicoes:
            with (
                self.subTest(headers=dict(request.headers)),
                self.assertRaises(AuthenticationFailed),
            ):
                AutenticacaoApiKeyEBearer().authenticate(request)

    @override_settings(BEARER_TOKEN_ALGORITHMS=["HS512"])
    def test_recusa_algoritmo_fora_da_configuracao(self) -> None:
        """Recusa hash divergente do permitido."""
        with self.assertRaises(AuthenticationFailed):
            AutenticacaoBearer().authenticate(self.requisicao(gerar_token()))

    @override_settings(
        BEARER_TOKEN_SIGNING_KEY="outra-chave-sintetica-para-testes-do-bearer"
    )
    def test_recusa_token_assinado_com_outra_chave(self) -> None:
        """Recusa o token quando a assinatura não confere."""
        with self.assertRaises(AuthenticationFailed):
            AutenticacaoBearer().authenticate(self.requisicao(gerar_token()))

    def test_recusa_cabecalho_bearer_incompleto(self) -> None:
        """Recusa um cabeçalho Bearer sem token."""
        request = Request(
            APIRequestFactory().get("/", HTTP_AUTHORIZATION="Bearer")
        )
        with self.assertRaises(AuthenticationFailed):
            AutenticacaoBearer().authenticate(request)

    def test_aceita_role_unica_como_texto(self) -> None:
        """Reconhece a única permissão emitida."""
        usuario = self.requisicao(gerar_token(roles="64")).user
        assert isinstance(usuario, UsuarioSGP)
        self.assertEqual(usuario.permissoes, {"64"})

    def test_recusa_dados_de_auditoria_acima_do_limite(self) -> None:
        """Recusa nome ou RF que excede colunas de auditoria."""
        for dados in ({"nome": "a" * 201}, {"rf": "1" * 101}):
            with self.subTest(campo=next(iter(dados))):
                request = self.requisicao(gerar_token(**dados))
                with self.assertRaises(NegocioError) as erro:
                    exigir_usuario(request)
                self.assertEqual(
                    erro.exception.codigo, "USUARIO_AUDITORIA_INVALIDO"
                )

    def test_recusa_claims_invalidas(self) -> None:
        """Recusa perfil, roles, validade, emissor e audiência inválidos."""
        for claims in (
            {"perfil": "invalido"},
            {"roles": "64,88"},
            {"roles": None},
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
