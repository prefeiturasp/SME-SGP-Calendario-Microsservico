"""Validações dos dados do domínio de calendário."""

from collections.abc import Mapping
from typing import Final, TypedDict
from uuid import UUID

from apps.calendario.erros import (
    CODIGO_CAMPO_OBRIGATORIO,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NOME_INVALIDO,
    CODIGO_PERIODO_INVALIDO,
    CODIGO_SEMESTRE_NAO_PERMITIDO,
    CODIGO_SEMESTRE_OBRIGATORIO,
    CODIGO_SITUACAO_INVALIDA,
    CODIGO_UUID_INVALIDO,
    MENSAGEM_CAMPO_OBRIGATORIO,
    MENSAGEM_MODALIDADE_UUID_INVALIDA,
    MENSAGEM_NOME_NAO_TEXTUAL,
    MENSAGEM_NOME_TAMANHO_INVALIDO,
    MENSAGEM_PERIODO_INVALIDO,
    MENSAGEM_SEMESTRE_NAO_PERMITIDO,
    MENSAGEM_SEMESTRE_OBRIGATORIO,
    MENSAGEM_SITUACAO_INVALIDA,
    MENSAGEM_UUID_INVALIDO,
)
from apps.calendario.exceptions import TipoCalendarioError
from apps.core.constants import Periodo

PERIODOS_VALIDOS: Final = frozenset(periodo.value for periodo in Periodo)
MODALIDADES_COM_SEMESTRE: Final = frozenset({"EJA", "CELP"})


class DadosTipoCalendarioValidos(TypedDict):
    """Representa os dados de tipo de calendário prontos para persistência."""

    nome: str
    ano_letivo: object
    periodo: int
    situacao: bool
    modalidade_id: int
    semestre: object


class ValidadorTipoCalendario:
    """Valida e normaliza campos de um tipo de calendário."""

    def validar_modalidade_uuid(self, valor: object) -> UUID:
        """Valida a modalidade representada pelo UUID.

        Args:
            valor: Identificador recebido no contrato do caso de uso.

        Returns:
            UUID normalizado da modalidade.

        Raises:
            TipoCalendarioError: Quando o identificador está ausente ou
                possui formato inválido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "modalidade")
        try:
            return UUID(str(valor))
        except (TypeError, ValueError, AttributeError) as erro:
            raise TipoCalendarioError(
                CODIGO_MODALIDADE_INVALIDA,
                MENSAGEM_MODALIDADE_UUID_INVALIDA,
            ) from erro

    @staticmethod
    def validar_codigo_uuid(valor: object) -> UUID:
        """Valida o UUID usado para identificar um tipo de calendário.

        Args:
            valor: UUID recebido pelo caso de uso.

        Returns:
            UUID normalizado do tipo de calendário.

        Raises:
            TipoCalendarioError: Quando o valor não representa um UUID.
        """
        try:
            return UUID(str(valor))
        except (TypeError, ValueError, AttributeError) as erro:
            raise TipoCalendarioError(
                CODIGO_UUID_INVALIDO,
                MENSAGEM_UUID_INVALIDO,
            ) from erro

    def validar_codigos_uuid(self, valores: list[object]) -> list[UUID]:
        """Valida UUIDs usados para identificar tipos de calendário."""
        return [self.validar_codigo_uuid(valor) for valor in valores]

    def validar(
        self,
        dados: Mapping[str, object],
        modalidade: Mapping[str, object],
    ) -> DadosTipoCalendarioValidos:
        """Valida e normaliza todos os campos do tipo de calendário.

        Args:
            dados: Campos recebidos pelo caso de uso.
            modalidade: Modalidade encontrada para o identificador informado.

        Returns:
            Campos normalizados e prontos para persistência.

        Raises:
            TipoCalendarioError: Quando alguma regra de dados não é
                atendida.
        """
        self.validar_modalidade_uuid(dados.get("modalidade"))
        modalidade_id = modalidade.get("id")
        if not isinstance(modalidade_id, int):
            raise TipoCalendarioError(
                CODIGO_MODALIDADE_INVALIDA,
                MENSAGEM_MODALIDADE_UUID_INVALIDA,
            )
        semestre = dados.get("semestre")
        self._validar_semestre(modalidade, semestre)
        return {
            "nome": self._validar_nome(dados.get("nome")),
            "ano_letivo": self._obter_campo_obrigatorio(
                dados,
                "ano_letivo",
            ),
            "periodo": self._validar_periodo(dados.get("periodo")),
            "situacao": self._validar_situacao(dados.get("situacao", True)),
            "modalidade_id": modalidade_id,
            "semestre": semestre,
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
            TipoCalendarioError: Quando o campo não foi informado.
        """
        valor = dados.get(campo)
        if valor is None:
            raise TipoCalendarioError(
                CODIGO_CAMPO_OBRIGATORIO,
                MENSAGEM_CAMPO_OBRIGATORIO.format(campo=campo),
            )
        return valor

    def _validar_nome(self, valor: object) -> str:
        """Valida e normaliza o nome do tipo de calendário.

        Args:
            valor: Nome recebido pelo caso de uso.

        Returns:
            Nome sem espaços nas extremidades.

        Raises:
            TipoCalendarioError: Quando o nome está ausente, não é texto
                ou possui tamanho fora do intervalo permitido.
        """
        if valor is None:
            self._obter_campo_obrigatorio({}, "nome")
        if not isinstance(valor, str):
            raise TipoCalendarioError(
                CODIGO_NOME_INVALIDO,
                MENSAGEM_NOME_NAO_TEXTUAL,
            )
        nome = valor.strip()
        if not 1 <= len(nome) <= 50:
            raise TipoCalendarioError(
                CODIGO_NOME_INVALIDO,
                MENSAGEM_NOME_TAMANHO_INVALIDO,
            )
        return nome

    @staticmethod
    def _validar_periodo(valor: object) -> int:
        """Valida o período anual ou semestral.

        Args:
            valor: Código do período recebido pelo caso de uso.

        Returns:
            Código do período validado.

        Raises:
            TipoCalendarioError: Quando o código não representa um período
                permitido.
        """
        if (
            not isinstance(valor, int)
            or isinstance(valor, bool)
            or valor not in PERIODOS_VALIDOS
        ):
            raise TipoCalendarioError(
                CODIGO_PERIODO_INVALIDO,
                MENSAGEM_PERIODO_INVALIDO,
            )
        return valor

    @staticmethod
    def _validar_situacao(valor: object) -> bool:
        """Valida a situação ativa ou inativa.

        Args:
            valor: Situação recebida pelo caso de uso.

        Returns:
            Situação booleana validada.

        Raises:
            TipoCalendarioError: Quando a situação não é booleana.
        """
        if not isinstance(valor, bool):
            raise TipoCalendarioError(
                CODIGO_SITUACAO_INVALIDA,
                MENSAGEM_SITUACAO_INVALIDA,
            )
        return valor

    @staticmethod
    def _validar_semestre(
        modalidade: Mapping[str, object],
        semestre: object,
    ) -> None:
        """Valida a presença do semestre conforme a modalidade.

        Args:
            modalidade: Modalidade encontrada para o tipo de calendário.
            semestre: Semestre recebido, quando aplicável.

        Raises:
            TipoCalendarioError: Quando o semestre está ausente para EJA ou
                CELP, ou foi informado para outra modalidade.
        """
        descricao = str(modalidade.get("descricao") or "").strip().upper()
        exige_semestre = descricao in MODALIDADES_COM_SEMESTRE
        if exige_semestre and semestre is None:
            raise TipoCalendarioError(
                CODIGO_SEMESTRE_OBRIGATORIO,
                MENSAGEM_SEMESTRE_OBRIGATORIO,
            )
        if not exige_semestre and semestre is not None:
            raise TipoCalendarioError(
                CODIGO_SEMESTRE_NAO_PERMITIDO,
                MENSAGEM_SEMESTRE_NAO_PERMITIDO,
            )
