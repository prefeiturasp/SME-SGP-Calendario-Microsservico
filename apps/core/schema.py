"""Descrição da autenticação por API Key no schema OpenAPI."""

from typing import Any

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.openapi import AutoSchema as AutoSchemaBase


class AutenticacaoApiKeyExtensao(OpenApiAuthenticationExtension):
    """Documenta a API Key enviada em header."""

    target_class = "apps.core.authentication.AutenticacaoApiKey"
    name = "ApiKey"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        """Descreve o header que carrega a chave.

        Args:
            auto_schema: Gerador do schema da operação.

        Returns:
            Definição do esquema de segurança.
        """
        return {
            "type": "apiKey",
            "in": "header",
            "name": settings.API_KEY_HEADER,
        }


class AutenticacaoBearerExtensao(OpenApiAuthenticationExtension):
    """Documenta a autenticação Bearer."""

    target_class = "apps.core.authentication.AutenticacaoBearer"
    name = "Bearer"

    def get_security_definition(self, auto_schema: Any) -> dict[str, str]:
        """Retorna o esquema Bearer JWT para o OpenAPI."""
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}


class AutoSchema(AutoSchemaBase):
    """Documenta o corpo da requisição em DELETE nas views que o aceitam."""

    def _get_request_body(self, direction: str = "request") -> Any:
        """Gera o corpo da requisição, inclusive em DELETE.

        O gerador ignora o corpo de DELETE por padrão. Nas views com
        ``corpo_em_delete`` ligado, o corpo é gerado como no POST.

        Args:
            direction: Se o corpo é da requisição ou da resposta.

        Returns:
            Corpo da requisição no formato OpenAPI, ou nada.
        """
        aceita = getattr(self.view, "corpo_em_delete", False)
        if self.method != "DELETE" or not aceita:
            return super()._get_request_body(direction)
        self.method = "POST"
        try:
            return super()._get_request_body(direction)
        finally:
            self.method = "DELETE"
