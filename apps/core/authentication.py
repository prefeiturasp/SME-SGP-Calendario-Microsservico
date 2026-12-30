"""Autenticação de serviços por API Key e de usuários por Bearer."""

import hmac
from dataclasses import dataclass
from uuid import UUID

import jwt
from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication
from rest_framework.request import Request

from apps.core.auditoria import UsuarioAuditoria


class UsuarioServico:
    """Representa o serviço que chamou a API com uma API Key válida.

    Não existe usuário final: a chave indica apenas que a chamada vem de
    um serviço autorizado.
    """

    is_authenticated = True
    is_active = True
    is_anonymous = False

    def __str__(self) -> str:
        """Retorna um nome legível para logs."""
        return "servico-autenticado"


class AutenticacaoApiKey(BaseAuthentication):
    """Autentica requisições pela API Key enviada em um header HTTP.

    O nome do header vem de ``settings.API_KEY_HEADER`` e o valor
    esperado, de ``settings.API_KEY``.
    """

    def authenticate(
        self, request: Request
    ) -> tuple[UsuarioServico, None] | None:
        """Valida a API Key recebida no header.

        Args:
            request: Requisição HTTP recebida.

        Returns:
            Tupla ``(UsuarioServico, None)`` quando a chave é válida, ou
            None quando o header não foi enviado.

        Raises:
            AuthenticationFailed: Se a chave enviada for inválida ou se
                ``API_KEY`` não estiver configurada no ambiente.
        """
        chave_recebida = request.headers.get(settings.API_KEY_HEADER)
        if chave_recebida is None:
            return None

        chave_esperada = settings.API_KEY
        if not chave_esperada or not hmac.compare_digest(
            chave_recebida.encode(), chave_esperada.encode()
        ):
            raise exceptions.AuthenticationFailed("API Key inválida.")

        return UsuarioServico(), None

    def authenticate_header(self, request: Request) -> str:
        """Informa o header esperado nas respostas 401.

        Args:
            request: Requisição HTTP recebida.

        Returns:
            Nome do header da API Key, enviado em ``WWW-Authenticate``.
        """
        return str(settings.API_KEY_HEADER)


@dataclass(frozen=True)
class UsuarioSGP:
    """Usuário do NOVO-SGP e permissões do perfil ativo."""

    login: str
    perfil: UUID
    auditoria: UsuarioAuditoria
    permissoes: frozenset[str]

    is_authenticated = True


class AutenticacaoBearer(BaseAuthentication):
    """Autentica usuários com o token do NOVO-SGP."""

    def authenticate(self, request: Request) -> tuple[UsuarioSGP, None] | None:
        """Valida o Bearer token e retorna o usuário.

        Returns:
            Usuário e None para o campo de credencial, ou None
            quando a requisição não usa Bearer.

        Raises:
            AuthenticationFailed: Se o Bearer ou suas claims forem inválidos.
        """
        partes = request.headers.get("Authorization", "").split()
        if not partes or partes[0].lower() != "bearer":
            return None

        chave = settings.BEARER_TOKEN_SIGNING_KEY
        emissor = settings.BEARER_TOKEN_ISSUER
        audiencia = settings.BEARER_TOKEN_AUDIENCE
        algoritmos = settings.BEARER_TOKEN_ALGORITHMS
        if len(partes) != 2 or not all(
            (chave, emissor, audiencia, algoritmos)
        ):
            raise exceptions.AuthenticationFailed("Token inválido.")

        try:
            claims = jwt.decode(
                partes[1],
                chave,
                algorithms=algoritmos,
                audience=audiencia,
                issuer=emissor,
                options={
                    "require": [
                        "exp",
                        "iss",
                        "aud",
                        "login",
                        "perfil",
                        "nome",
                        "rf",
                    ],
                },
            )
            perfil = UUID(claims["perfil"])
        except (jwt.PyJWTError, AttributeError, TypeError, ValueError) as erro:
            raise exceptions.AuthenticationFailed(
                "Token inválido ou expirado."
            ) from erro

        login, nome, rf = (
            claims["login"],
            claims["nome"],
            claims["rf"],
        )
        roles = claims.get("roles", [])
        if isinstance(roles, str):
            roles = [roles]
        if (
            not all(
                isinstance(campo, str) and campo.strip()
                for campo in (login, nome, rf)
            )
            or not isinstance(roles, list)
            or not all(
                isinstance(role, str) and role.isascii() and role.isdecimal()
                for role in roles
            )
        ):
            raise exceptions.AuthenticationFailed("Claims inválidas.")

        return (
            UsuarioSGP(
                login,
                perfil,
                UsuarioAuditoria(nome=nome, rf=rf, perfil=perfil),
                frozenset(roles),
            ),
            None,
        )

    def authenticate_header(self, request: Request) -> str:
        """Retorna o tipo de autenticação."""
        return "Bearer"


class AutenticacaoApiKeyEBearer(BaseAuthentication):
    """Exige a chave do serviço e o token do usuário na mesma requisição."""

    def authenticate(self, request: Request) -> tuple[UsuarioSGP, None]:
        """Valida primeiro a API Key e depois identifica o usuário."""
        if AutenticacaoApiKey().authenticate(request) is None:
            raise exceptions.AuthenticationFailed("API Key não informada.")
        usuario = AutenticacaoBearer().authenticate(request)
        if usuario is None:
            raise exceptions.AuthenticationFailed("Token não informado.")
        return usuario

    def authenticate_header(self, request: Request) -> str:
        """Informa os dois mecanismos esperados pela rota."""
        return f"{settings.API_KEY_HEADER}, Bearer"
