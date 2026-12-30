"""Validações próprias do cadastro de eventos e de tipos de evento.

Funções puras, sem acesso a banco e sem HTTP. Verificam campos
obrigatórios, tamanho dos textos, descrição, feriado, bimestre, data final
e nível de cadastro. Datas, letivo, feriado e domingo são validados pelo
motor de dias letivos.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypedDict
from uuid import UUID

from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.eventos.constants import (
    TAMANHO_MAXIMO_DESCRICAO,
    TAMANHO_MAXIMO_NOME,
    TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO,
    TIPOS_BIMESTRE_OBRIGATORIO,
    TIPOS_DESCRICAO_OBRIGATORIA,
)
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
    MENSAGENS_ERRO_EVENTO,
    CodigoErroEvento,
)
from apps.eventos.exceptions import TipoEventoError


@dataclass(frozen=True)
class ViolacaoCampo:
    """Regra não atendida, com o campo do payload a que se refere."""

    codigo: str
    mensagem: str
    campo: str


class _Escopo(StrEnum):
    """Nível em que o evento está sendo cadastrado."""

    SME = "SME"
    DRE = "DRE"
    UE = "UE"


_ESCOPOS_POR_LOCAL = {
    LocalOcorrencia.UE: {_Escopo.UE},
    LocalOcorrencia.DRE: {_Escopo.DRE},
    LocalOcorrencia.SME: {_Escopo.SME},
    LocalOcorrencia.SME_UE: {_Escopo.SME, _Escopo.UE},
    LocalOcorrencia.TODOS: {_Escopo.SME, _Escopo.DRE, _Escopo.UE},
}


def _violacao(codigo: CodigoErroEvento, campo: str) -> ViolacaoCampo:
    """Monta a violação com a mensagem padrão do código.

    Args:
        codigo: Código do erro.
        campo: Campo do payload.

    Returns:
        Violação pronta para o erro de domínio.
    """
    return ViolacaoCampo(codigo.value, MENSAGENS_ERRO_EVENTO[codigo], campo)


def _vazio(valor: Any) -> bool:
    """Indica se o valor não foi informado.

    Args:
        valor: Valor do payload.

    Returns:
        Verdadeiro para valor nulo e para texto em branco.
    """
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _campos_basicos(dados: Mapping[str, Any]) -> list[ViolacaoCampo]:
    """Confere obrigatoriedade e tamanho dos campos fixos.

    Args:
        dados: Payload do evento.

    Returns:
        Violações encontradas.
    """
    obrigatorios = (
        "nome",
        "tipo_calendario_id",
        "tipo_evento_id",
        "data_inicio",
    )
    violacoes = [
        _violacao(CodigoErroEvento.CAMPO_OBRIGATORIO, campo)
        for campo in obrigatorios
        if _vazio(dados.get(campo))
    ]
    limites = (
        ("nome", TAMANHO_MAXIMO_NOME),
        ("descricao", TAMANHO_MAXIMO_DESCRICAO),
    )
    violacoes.extend(
        _violacao(CodigoErroEvento.CAMPO_EXCEDE_TAMANHO, campo)
        for campo, limite in limites
        if len(dados.get(campo) or "") > limite
    )
    if _ue_sem_dre(dados):
        violacoes.append(_violacao(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id"))
    return violacoes


def _ue_sem_dre(dados: Mapping[str, Any]) -> bool:
    """Indica se há UE sem DRE, combinação que o banco recusa.

    Args:
        dados: Payload do evento.

    Returns:
        Verdadeiro quando há UE e não há DRE.
    """
    return _vazio(dados.get("dre_id")) and not _vazio(dados.get("ue_id"))


def _escopo(dados: Mapping[str, Any]) -> _Escopo:
    """Descobre o nível do evento pelos códigos de DRE e UE.

    Args:
        dados: Payload do evento.

    Returns:
        UE quando há UE, DRE quando só há DRE, senão SME.
    """
    if not _vazio(dados.get("ue_id")):
        return _Escopo.UE
    if not _vazio(dados.get("dre_id")):
        return _Escopo.DRE
    return _Escopo.SME


def _nivel(
    dados: Mapping[str, Any], tipo: Mapping[str, Any]
) -> list[ViolacaoCampo]:
    """Confere o nível do evento contra o local de ocorrência do tipo.

    Args:
        dados: Payload do evento.
        tipo: Tipo de evento, com o local de ocorrência.

    Returns:
        Violações encontradas.
    """
    if _ue_sem_dre(dados):
        return []
    local = tipo.get("local_ocorrencia")
    if isinstance(local, int):
        try:
            local_ocorrencia = LocalOcorrencia(local)
        except ValueError:
            local_ocorrencia = None
    else:
        local_ocorrencia = None
    permitidos = (
        _ESCOPOS_POR_LOCAL.get(local_ocorrencia)
        if local_ocorrencia is not None
        else None
    )
    if permitidos is None or _escopo(dados) in permitidos:
        return []
    return [
        _violacao(CodigoErroEvento.LOCAL_OCORRENCIA_INVALIDO, "tipo_evento_id")
    ]


def _regras_do_tipo(
    dados: Mapping[str, Any], tipo: Mapping[str, Any]
) -> list[ViolacaoCampo]:
    """Aplica as regras que dependem do tipo de evento.

    Args:
        dados: Payload do evento.
        tipo: Tipo de evento, com o código e a forma de informar a data.

    Returns:
        Violações encontradas.
    """
    codigo = tipo.get("codigo")
    violacoes = []
    if codigo in TIPOS_DESCRICAO_OBRIGATORIA and _vazio(
        dados.get("descricao")
    ):
        violacoes.append(
            _violacao(CodigoErroEvento.DESCRICAO_OBRIGATORIA, "descricao")
        )
    if codigo == CodigoTipoEvento.FERIADO and _vazio(dados.get("feriado_id")):
        violacoes.append(
            _violacao(CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id")
        )
    if codigo in TIPOS_BIMESTRE_OBRIGATORIO and not dados.get("bimestre"):
        violacoes.append(
            _violacao(CodigoErroEvento.BIMESTRE_OBRIGATORIO, "bimestre")
        )
    if tipo.get("tipo_data") == TipoData.INICIO_FIM and _vazio(
        dados.get("data_fim")
    ):
        violacoes.append(
            _violacao(CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim")
        )
    return violacoes + _nivel(dados, tipo)


class ValidadorEvento:
    """Valida os dados de um evento pelas regras próprias do cadastro."""

    def validar(
        self, dados: Mapping[str, Any], tipo: Mapping[str, Any] | None = None
    ) -> list[ViolacaoCampo]:
        """Valida o evento pelas regras próprias do cadastro.

        Args:
            dados: Dados do evento recebidos na requisição.
            tipo: Tipo de evento. Sem ele, só são aplicadas as regras que
                não dependem do tipo.

        Returns:
            Violações encontradas; lista vazia quando o evento é válido.
        """
        violacoes = _campos_basicos(dados)
        if tipo is None:
            return violacoes
        return violacoes + _regras_do_tipo(dados, tipo)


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
            "codigo": CodigoTipoEvento.SEM_ATRIBUICAO,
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
