"""Cliente HTTP do MS Institucional."""

import logging
from http import HTTPStatus
from typing import cast

from django.conf import settings

from apps.core.cliente_http import ClienteServico, obter_cliente
from apps.core.excecoes import ErroDominio
from apps.institucional.constants import (
    CODIGO_INSTITUCIONAL_INDISPONIVEL,
    MENSAGEM_INSTITUCIONAL_INDISPONIVEL,
)

logger = logging.getLogger(__name__)


class ClienteInstitucional:
    """Consulta DREs e UEs no MS Institucional."""

    def __init__(self, http: ClienteServico) -> None:
        """Guarda o cliente HTTP configurado para o MS Institucional.

        Args:
            http: Cliente HTTP configurado para o MS Institucional.
        """
        self._http = http

    def buscar_dres(self, codigos: list[str]) -> object | None:
        """Busca DREs pelos códigos EOL.

        Args:
            codigos: Códigos EOL das DREs.

        Returns:
            Corpo JSON devolvido pelo MS, ou None para resposta 204.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        resposta = self._http.post("dres/", codigos)
        if resposta.status_code == HTTPStatus.NO_CONTENT:
            return None
        return cast(object, resposta.json())

    def buscar_ues(self, codigos: list[str]) -> object:
        """Busca unidades escolares pelos códigos EOL.

        Args:
            codigos: Códigos EOL das unidades escolares.

        Returns:
            Corpo JSON devolvido pelo MS.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        resposta = self._http.get(
            "escolas/unidades/",
            params={"codigos": codigos, "apenasParceiras": "false"},
        )
        return cast(object, resposta.json())


def obter_cliente_institucional() -> ClienteInstitucional:
    """Retorna o cliente do MS Institucional configurado para consulta.

    Raises:
        ErroDominio: Quando falta a URL ou a chave do MS na configuração.
    """
    config = settings.APIS_EXTERNAS["institucional"]
    if not config["URL"] or not config["API_KEY"]:
        logger.warning(
            "MS Institucional não configurado: INSTITUCIONAL_API_URL ou "
            "INSTITUCIONAL_API_KEY vazia."
        )
        raise ErroDominio(
            CODIGO_INSTITUCIONAL_INDISPONIVEL,
            MENSAGEM_INSTITUCIONAL_INDISPONIVEL,
        )
    return ClienteInstitucional(obter_cliente("institucional"))
