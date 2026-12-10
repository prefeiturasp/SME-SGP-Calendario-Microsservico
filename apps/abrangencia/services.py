"""Serviço que obtém a abrangência vigente do usuário no MS-Abrangência."""

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any
from uuid import UUID

import httpx

from apps.abrangencia.client import (
    ClienteAbrangencia,
    obter_cliente_abrangencia,
)
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.serializers import NivelAcessoVigenteSerializer
from apps.core.excecoes import ErroDominio

logger = logging.getLogger(__name__)


class ServicoAbrangencia:
    """Obtém o escopo do perfil ativo do usuário."""

    def __init__(self, cliente: ClienteAbrangencia | None = None) -> None:
        """Guarda o cliente do MS.

        Args:
            cliente: Cliente do MS-Abrangência, informado nos testes.
        """
        self._cliente = cliente

    def obter_vigente(self, login: str, perfil: UUID) -> AbrangenciaVigente:
        """Retorna a abrangência do perfil no nível de acesso vigente.

        Args:
            login: Login do usuário.
            perfil: Perfil ativo do usuário.

        Raises:
            ErroDominio: PERMISSION_DENIED quando o usuário não tem o perfil;
                ABRANGENCIA_INDISPONIVEL quando o MS não responde ou a
                resposta não serve.
        """
        cliente = self._cliente or obter_cliente_abrangencia()
        try:
            corpo = cliente.buscar_nivel_acesso_vigente(login, perfil)
        except httpx.HTTPStatusError as erro:
            raise _traduzir_erro_http(erro.response) from erro
        except httpx.TransportError as erro:
            raise _abrangencia_indisponivel() from erro
        except ValueError as erro:
            logger.warning("Resposta do MS-Abrangência inválida.")
            raise _abrangencia_indisponivel() from erro

        serializer = NivelAcessoVigenteSerializer(data=corpo)
        if not serializer.is_valid():
            logger.warning(
                "Resposta do MS-Abrangência recusada: %s", serializer.errors
            )
            raise _abrangencia_indisponivel()
        return _montar_abrangencia(serializer.validated_data)


def _traduzir_erro_http(resposta: httpx.Response) -> ErroDominio:
    if resposta.status_code != HTTPStatus.NOT_FOUND:
        return _abrangencia_indisponivel()
    try:
        texto = resposta.json()
    except ValueError:
        return _abrangencia_indisponivel()
    if not isinstance(texto, str) or not texto:
        return _abrangencia_indisponivel()
    return ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, texto)


def _abrangencia_indisponivel() -> ErroDominio:
    return ErroDominio(
        CODIGO_ABRANGENCIA_INDISPONIVEL, MENSAGEM_ABRANGENCIA_INDISPONIVEL
    )


def _montar_abrangencia(dados: Mapping[str, Any]) -> AbrangenciaVigente:
    return AbrangenciaVigente(
        TipoNivelAcesso(dados["tipo"]),
        frozenset(dados["dres"]),
        frozenset((ue["dre_codigo"], ue["ue_codigo"]) for ue in dados["ues"]),
    )
