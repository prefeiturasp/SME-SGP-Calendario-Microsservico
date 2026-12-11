"""Cliente HTTP do MS-Abrangência."""

import logging
from urllib.parse import quote
from uuid import UUID

from django.conf import settings

from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
)
from apps.core.cliente_http import ClienteServico, obter_cliente
from apps.core.excecoes import ErroDominio

logger = logging.getLogger(__name__)


class ClienteAbrangencia:
    """Consulta o MS-Abrangência."""

    def __init__(self, http: ClienteServico) -> None:
        """Guarda o cliente HTTP para o MS.

        Args:
            http: Cliente HTTP configurado para o MS-Abrangência.
        """
        self._http = http

    def buscar_nivel_acesso_vigente(self, login: str, perfil: UUID) -> object:
        """Retorna o nível de acesso vigente do perfil.

        Args:
            login: Login do usuário.
            perfil: Perfil ativo do usuário.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
        """
        login_codificado = quote(login, safe="")
        caminho = (
            f"usuarios/{login_codificado}/perfil/{perfil}/nivel-acesso-vigente"
        )
        return self._http.get(caminho).json()


def obter_cliente_abrangencia() -> ClienteAbrangencia:
    """Retorna o cliente do MS-Abrangência configurado para consulta.

    Raises:
        ErroDominio: Quando falta a URL ou a chave do MS na configuração.
    """
    config = settings.APIS_EXTERNAS["abrangencia"]
    if not config["URL"] or not config["API_KEY"]:
        logger.warning(
            "MS-Abrangência não configurado: ABRANGENCIA_API_URL ou "
            "ABRANGENCIA_API_KEY vazia."
        )
        raise ErroDominio(
            CODIGO_ABRANGENCIA_INDISPONIVEL, MENSAGEM_ABRANGENCIA_INDISPONIVEL
        )
    return ClienteAbrangencia(obter_cliente("abrangencia"))
