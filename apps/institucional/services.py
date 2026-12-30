"""Serviço de consulta aos dados institucionais do EOL."""

import logging
from collections.abc import Callable, Mapping
from typing import Any, TypeVar, cast

import httpx
from rest_framework import serializers

from apps.core.excecoes import ErroDominio
from apps.institucional.client import (
    ClienteInstitucional,
    obter_cliente_institucional,
)
from apps.institucional.constants import (
    CODIGO_INSTITUCIONAL_INDISPONIVEL,
    MENSAGEM_INSTITUCIONAL_INDISPONIVEL,
)
from apps.institucional.contratos import DreInstitucional, UeInstitucional
from apps.institucional.serializers import (
    DreRespostaSerializer,
    UeRespostaSerializer,
)

logger = logging.getLogger(__name__)
ContratoT = TypeVar("ContratoT", DreInstitucional, UeInstitucional)


class ServicoInstitucional:
    """Fornece dados institucionais normalizados para os demais apps."""

    def __init__(self, cliente: ClienteInstitucional | None = None) -> None:
        """Guarda o cliente informado ou usa o configurado no ambiente.

        Args:
            cliente: Cliente do MS Institucional, informado nos testes.
        """
        self._cliente = cliente

    def consultar_dres(
        self, codigos: list[str]
    ) -> dict[str, DreInstitucional]:
        """Consulta DREs e indexa o resultado pelo código EOL.

        Args:
            codigos: Códigos EOL das DREs.

        Returns:
            DREs encontradas, indexadas pelo código EOL.

        Raises:
            ErroDominio: Quando o MS falha ou devolve resposta inválida.
        """
        if not codigos:
            return {}
        dados = self._consultar(
            lambda cliente: cliente.buscar_dres(codigos),
            DreRespostaSerializer,
        )
        return self._indexar(
            dados,
            lambda item: DreInstitucional(
                codigo=cast(str, item["codigoDRE"]),
                nome=cast(str, item["nomeDRE"]),
                sigla=cast(str, item["siglaDRE"]),
            ),
        )

    def consultar_ues(self, codigos: list[str]) -> dict[str, UeInstitucional]:
        """Consulta UEs e indexa o resultado pelo código EOL.

        Args:
            codigos: Códigos EOL das unidades escolares.

        Returns:
            UEs encontradas, indexadas pelo código EOL.

        Raises:
            ErroDominio: Quando o MS falha ou devolve resposta inválida.
        """
        if not codigos:
            return {}
        dados = self._consultar(
            lambda cliente: cliente.buscar_ues(codigos),
            UeRespostaSerializer,
        )
        return self._indexar(
            dados,
            lambda item: UeInstitucional(
                codigo=cast(str, item["codigoEscola"]),
                nome=cast(str, item["nomeEscola"]),
                dre_codigo=cast(str, item["codigoDRE"]),
                dre_nome=cast(str, item["nomeDRE"]),
                dre_sigla=cast(str, item["siglaDRE"]),
                tipo_escola=cast(str, item["tipoEscola"]),
                sigla_tipo_escola=cast(str, item["siglaTipoEscola"]),
                codigo_tipo_escola=cast(int, item["codigoTipoEscola"]),
                tipo_escola_id=cast(int | None, item["tipoEscolaId"]),
                tipo_unidade_id=cast(int | None, item["tipoUnidadeId"]),
                subprefeitura_id=cast(int | None, item["subprefeituraId"]),
                dre_id=cast(str, item["dreId"]),
                codigo_integracao=cast(str | None, item["codigoIntegracao"]),
            ),
        )

    def obter_dre(self, codigo: str) -> DreInstitucional | None:
        """Obtém uma DRE pelo código EOL, quando existente."""
        return self.consultar_dres([codigo]).get(codigo)

    def obter_ue(self, codigo: str) -> UeInstitucional | None:
        """Obtém uma UE pelo código EOL, quando existente."""
        return self.consultar_ues([codigo]).get(codigo)

    def validar_ue_da_dre(self, ue_codigo: str, dre_codigo: str) -> bool:
        """Indica se a UE existe e pertence à DRE informada."""
        ue = self.obter_ue(ue_codigo)
        return ue is not None and ue["dre_codigo"] == dre_codigo

    def _consultar(
        self,
        consulta: Callable[[ClienteInstitucional], object | None],
        serializer: type[serializers.Serializer],
    ) -> list[dict[str, Any]]:
        cliente = self._cliente or obter_cliente_institucional()
        try:
            corpo = consulta(cliente)
        except (httpx.HTTPError, ValueError) as erro:
            logger.warning("Falha ao consultar o MS Institucional.")
            raise _institucional_indisponivel() from erro
        if corpo is None:
            return []
        validador = serializer(data=corpo, many=True)
        if not validador.is_valid():
            logger.warning(
                "Resposta do MS Institucional recusada: %s",
                validador.errors,
            )
            raise _institucional_indisponivel()
        return cast(list[dict[str, Any]], validador.validated_data)

    @staticmethod
    def _indexar(
        dados: list[dict[str, Any]],
        montar: Callable[[Mapping[str, Any]], ContratoT],
    ) -> dict[str, ContratoT]:
        resultado: dict[str, ContratoT] = {}
        for item in dados:
            contrato = montar(item)
            codigo = contrato["codigo"]
            if codigo in resultado:
                logger.warning(
                    "Resposta do MS Institucional contém código duplicado."
                )
                raise _institucional_indisponivel()
            resultado[codigo] = contrato
        return resultado


def _institucional_indisponivel() -> ErroDominio:
    """Cria o erro padrão para falha da integração institucional."""
    return ErroDominio(
        CODIGO_INSTITUCIONAL_INDISPONIVEL,
        MENSAGEM_INSTITUCIONAL_INDISPONIVEL,
    )
