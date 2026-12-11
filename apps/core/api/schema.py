"""Extensões do schema OpenAPI da aplicação."""

from typing import Any, cast

from drf_spectacular.openapi import AutoSchema

from apps.core.serializers import ErroSerializer

ERROS_DE_AUTENTICACAO_E_PERMISSAO = {401: ErroSerializer, 403: ErroSerializer}


class AutoSchemaComCorpoDelete(AutoSchema):
    """Documenta o corpo declarado explicitamente em operações DELETE."""

    def _get_request_body(
        self, direction: str = "request"
    ) -> dict[str, Any] | None:
        """Gera o corpo do DELETE com o mesmo tratamento dos demais verbos."""
        metodo_original = self.method
        if metodo_original != "DELETE":
            return cast(
                dict[str, Any] | None,
                super()._get_request_body(direction),
            )

        self.method = "POST"
        try:
            return cast(
                dict[str, Any] | None,
                super()._get_request_body(direction),
            )
        finally:
            self.method = metodo_original
