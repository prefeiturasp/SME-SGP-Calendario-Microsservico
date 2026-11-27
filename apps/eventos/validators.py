"""Validações dos dados do domínio de calendário."""

from collections.abc import Mapping
from typing import Any, TypedDict
from uuid import UUID

from apps.core.constants import EventoLetivo, LocalOcorrencia, TipoData
from apps.eventos.constants import TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO
from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
    CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
    MENSAGEM_CAMPO_OBRIGATORIO,
    MENSAGEM_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_NAO_TEXTUAL,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_TAMANHO_INVALIDO,
    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO,
    MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
    MENSAGEM_TIPO_EVENTO_PAGINA_INVALIDA,
    MENSAGEM_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    MENSAGEM_TIPO_EVENTO_TIPO_DATA_INVALIDO,
)
from apps.eventos.exceptions import TipoEventoError


class DadosTipoEventoValidos(TypedDict):
    """Representa os dados de tipo de evento prontos para persistência."""

    descricao: str
    local_ocorrencia: object
    letivo: object
    concomitancia: bool
    tipo_data: object
    dependencia: bool
    ativo: bool
    codigo: int


class ValidadorTipoEvento:
    """Valida e normaliza campos de um tipo de evento."""

    def validar_parametros_listagem(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
        *,
        descricao: str,
        local_ocorrencia: int | None,
        letivo: int | None,
    ) -> None:
        """Valida os parâmetros de listagem.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            descricao: Descrição do tipo de evento.
            local_ocorrencia: Local de ocorrência do tipo de evento.
            letivo: Indicador se o tipo de evento é letivo.
        """
        if not isinstance(pagina_atual, int) or pagina_atual < 0:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
                MENSAGEM_TIPO_EVENTO_PAGINA_INVALIDA,
            )
        if not isinstance(tamanho_pagina, int) or tamanho_pagina <= 0:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
                MENSAGEM_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
            )

        if descricao:
            self._validar_descricao(descricao)
        if local_ocorrencia:
            self._validar_local_ocorrencia(local_ocorrencia)
        if letivo:
            self._validar_letivo(letivo)

    def validar_campos_formulario(self, dados: Mapping[str, object]) -> None:
        """Valida os campos do formulário de tipo de evento.

        Args:
            dados: Campos recebidos pelo formulário.
        """
        self._validar_descricao(dados.get("descricao"))
        self._validar_local_ocorrencia(dados.get("local_ocorrencia"))
        self._validar_letivo(dados.get("letivo"))
        self._validar_tipo_data(dados.get("tipo_data"))

    def validar(
        self,
        dados: Mapping[str, Any],
    ) -> DadosTipoEventoValidos:
        """Valida e normaliza todos os campos do tipo de evento.

        Args:
            dados: Campos recebidos pelo caso de uso.

        Returns:
            Campos normalizados e prontos para persistência.

        Raises:
            TipoEventoError: Quando alguma regra de dados não é
                atendida.
        """
        self.validar_campos_formulario(dados)

        return {
            "descricao": dados.get("descricao", ""),
            "local_ocorrencia": dados.get("local_ocorrencia"),
            "letivo": dados.get("letivo"),
            "concomitancia": dados.get("concomitancia", False),
            "tipo_data": dados.get("tipo_data"),
            "dependencia": dados.get("dependencia", False),
            "ativo": dados.get("ativo", True),
            "codigo": 0,
        }

    @staticmethod
    def _obter_campo_obrigatorio(
        dados: Mapping[str, object],
        campo: str,
    ) -> object:
        """Obtém o valor de um campo que não admite ausência.

        Args:
            dados: Campos recebidos pelo caso de uso.
            campo: Nome do campo obrigatório.

        Returns:
            Valor informado para o campo.

        Raises:
            TipoEventoError: Quando o campo não foi informado.
        """
        valor = dados.get(campo)
        if valor is None:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                MENSAGEM_CAMPO_OBRIGATORIO.format(campo=campo),
            )
        return valor

    def validar_codigos_uuid(self, codigos_uuid: list[object]) -> list[UUID]:
        """Valida os códigos de tipo de evento representado pelo UUID.

        Args:
            codigos_uuid: Identificador recebido no contrato do caso de uso.

        Returns:
            Lista de UUIDs validados.

        Raises:
            TipoEventoError: Quando o identificador está ausente ou
                possui formato inválido.
        """
        if codigos_uuid is None:
            self._obter_campo_obrigatorio({}, "codigos_uuid")
        try:
            return [UUID(str(codigo)) for codigo in codigos_uuid]
        except (TypeError, ValueError, AttributeError) as erro:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
                MENSAGEM_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            ) from erro

    def _validar_descricao(self, valor: object) -> None:
        """Valida e normaliza a descrição do tipo de evento.

        Args:
            valor: Descrição recebida pelo caso de uso.

        Returns:
            Descrição sem espaços nas extremidades.

        Raises:
            TipoEventoError: Quando a descrição está ausente, não é texto
                ou possui tamanho fora do intervalo permitido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "descricao")

        if not isinstance(valor, str):
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
                MENSAGEM_TIPO_EVENTO_DESCRICAO_NAO_TEXTUAL,
            )

        if not 1 <= len(valor) <= 50:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
                MENSAGEM_TIPO_EVENTO_DESCRICAO_TAMANHO_INVALIDO.format(
                    tamanho_maximo=TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO
                ),
            )

    def _validar_letivo(self, valor: object) -> None:
        """Valida o campo letivo em sim, não ou opcional.

        Args:
            valor: Código do campo letivo recebido pelo caso de uso.

        Raises:
            TipoEventoError: Quando o valor não representa um letivo
                permitido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "letivo")
        if not isinstance(valor, int) or valor not in EventoLetivo:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
                MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO,
            )

    def _validar_local_ocorrencia(self, valor: object) -> None:
        """Valida o campo de local de ocorrência.

        Args:
            valor: Local de ocorrência recebido pelo caso de uso.

        Raises:
            TipoEventoError: Quando o valor não representa um local de
                ocorrência permitido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "local_ocorrencia")
        if not isinstance(valor, int) or valor not in LocalOcorrencia:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
                MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            )

    def _validar_tipo_data(self, valor: object) -> None:
        """Valida o campo de tipo de data.

        Args:
            valor: Tipo de data recebido pelo caso de uso.

        Raises:
            TipoEventoError: Quando o valor não representa um tipo de
                data permitido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "tipo_data")
        if not isinstance(valor, int) or valor not in TipoData:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
                MENSAGEM_TIPO_EVENTO_TIPO_DATA_INVALIDO,
            )

    def mensagem_descricao_duplicada(self, descricao_duplicada: bool) -> None:
        """Exibe uma mensagem de erro quando a descrição está duplicada.

        Args:
            descricao_duplicada: Indica se a descrição está duplicada.

        Raises:
            TipoEventoError: Quando a descrição do tipo está duplicada.
        """
        if descricao_duplicada:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
                MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            )

    def mensagem_exclusao_bloqueada_por_eventos(
        self, possui_eventos: bool
    ) -> None:
        """Exibe uma mensagem de erro quando o tipo possui um evento associado.

        Args:
            possui_eventos: Indica se o tipo de evento possui evento associado.

        Raises:
            TipoEventoError: Quando o tipo possui um evento associado.
        """
        if possui_eventos:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            )

    def mensagem_evento_nao_encontrado(self, existente: bool) -> None:
        """Exibe uma mensagem de erro quando o evento não é encontrado.

        Args:
            existente: Indica se o evento existe.

        Raises:
            TipoEventoError: Quando o evento não é encontrado.
        """
        if not existente:
            raise TipoEventoError(
                CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
                MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
            )
