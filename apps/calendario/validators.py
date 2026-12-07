"""Validações dos dados do domínio de calendário."""

from collections.abc import Mapping
from datetime import date, datetime
from enum import IntEnum
from typing import Final, TypedDict
from uuid import UUID

from apps.calendario.constants import (
    ANO_FERIADO_FIXO,
    TAMANHO_MAXIMO_NOME_FERIADO,
    AbrangenciaFeriado,
)
from apps.calendario.erros import (
    CODIGO_CAMPO_OBRIGATORIO,
    CODIGO_FERIADO_ABRANGENCIA_INVALIDA,
    CODIGO_FERIADO_DATA_INVALIDA,
    CODIGO_FERIADO_NOME_INVALIDO,
    CODIGO_FERIADO_SELECAO_VAZIA,
    CODIGO_FERIADO_SITUACAO_INVALIDA,
    CODIGO_FERIADO_TIPO_INVALIDO,
    CODIGO_FERIADO_UUID_INVALIDO,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NOME_INVALIDO,
    CODIGO_PERIODO_INCOMPATIVEL_MODALIDADE,
    CODIGO_PERIODO_INVALIDO,
    CODIGO_SEMESTRE_NAO_PERMITIDO,
    CODIGO_SEMESTRE_OBRIGATORIO,
    CODIGO_SITUACAO_INVALIDA,
    CODIGO_UUID_INVALIDO,
    MENSAGEM_CAMPO_OBRIGATORIO,
    MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
    MENSAGEM_FERIADO_DATA_29_FEVEREIRO,
    MENSAGEM_FERIADO_DATA_OBRIGATORIA,
    MENSAGEM_FERIADO_NOME_OBRIGATORIO,
    MENSAGEM_FERIADO_NOME_TAMANHO,
    MENSAGEM_FERIADO_SELECAO_VAZIA,
    MENSAGEM_FERIADO_SITUACAO_INVALIDA,
    MENSAGEM_FERIADO_TIPO_INVALIDO,
    MENSAGEM_FERIADO_UUID_INVALIDO,
    MENSAGEM_MODALIDADE_UUID_INVALIDA,
    MENSAGEM_NOME_NAO_TEXTUAL,
    MENSAGEM_NOME_TAMANHO_INVALIDO,
    MENSAGEM_PERIODO_INCOMPATIVEL_MODALIDADE,
    MENSAGEM_PERIODO_INVALIDO,
    MENSAGEM_SEMESTRE_NAO_PERMITIDO,
    MENSAGEM_SEMESTRE_OBRIGATORIO,
    MENSAGEM_SITUACAO_INVALIDA,
    MENSAGEM_UUID_INVALIDO,
)
from apps.calendario.exceptions import (
    FeriadoCalendarioError,
    TipoCalendarioError,
)
from apps.core.constants import Periodo, TipoFeriado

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
        periodo = self._validar_periodo(dados.get("periodo"))
        self._validar_periodo_da_modalidade(modalidade, periodo)
        return {
            "nome": self._validar_nome(dados.get("nome")),
            "ano_letivo": self._obter_campo_obrigatorio(
                dados,
                "ano_letivo",
            ),
            "periodo": periodo,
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
    def _validar_periodo_da_modalidade(
        modalidade: Mapping[str, object],
        periodo: int,
    ) -> None:
        """Valida a duração permitida para a modalidade.

        Args:
            modalidade: Modalidade encontrada para o tipo de calendário.
            periodo: Código da duração anual ou semestral.

        Raises:
            TipoCalendarioError: Quando EJA ou CELP não são semestrais ou
                outra modalidade não é anual.
        """
        descricao = str(modalidade.get("descricao") or "").strip().upper()
        periodo_esperado = (
            Periodo.SEMESTRAL
            if descricao in MODALIDADES_COM_SEMESTRE
            else Periodo.ANUAL
        )
        if periodo != periodo_esperado:
            raise TipoCalendarioError(
                CODIGO_PERIODO_INCOMPATIVEL_MODALIDADE,
                MENSAGEM_PERIODO_INCOMPATIVEL_MODALIDADE,
            )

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


class DadosFeriadoCalendarioValidos(TypedDict):
    """Representa os dados de tipo de feriado prontos para persistência."""

    nome: str
    abrangencia: int
    tipo: int
    data_feriado: date
    ativo: bool


def _codigo_do_enum(valor: object, codigos: type[IntEnum]) -> int | None:
    """Confere se o valor é um dos códigos inteiros do enum.

    Args:
        valor: Valor recebido.
        codigos: Enum com os códigos aceitos.

    Returns:
        O código, quando é inteiro (não booleano) e está no enum; senão,
        None.
    """
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    try:
        return codigos(valor).value
    except ValueError:
        return None


class ValidadorFeriadoCalendario:
    """Valida e normaliza os campos de um tipo de feriado."""

    def validar(
        self,
        dados: Mapping[str, object],
    ) -> DadosFeriadoCalendarioValidos:
        """Valida os cinco campos obrigatórios e normaliza os valores.

        Só os campos de negócio são lidos: autoria e exclusão enviadas nos
        dados são ignoradas.

        Args:
            dados: Nome, abrangência, tipo, data do feriado e situação.

        Returns:
            Dados prontos para gravação. No Fixo, a data vai para o ano
            1900.

        Raises:
            FeriadoCalendarioError: Na primeira regra não atendida.
        """
        nome = self._validar_nome(dados.get("nome"))
        abrangencia = _codigo_do_enum(
            dados.get("abrangencia"), AbrangenciaFeriado
        )
        if abrangencia is None:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_ABRANGENCIA_INVALIDA,
                MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
            )
        tipo = _codigo_do_enum(dados.get("tipo"), TipoFeriado)
        if tipo is None:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_TIPO_INVALIDO,
                MENSAGEM_FERIADO_TIPO_INVALIDO,
            )
        data_feriado = self._validar_data(dados.get("data_feriado"), tipo)
        ativo = dados.get("ativo")
        if not isinstance(ativo, bool):
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_SITUACAO_INVALIDA,
                MENSAGEM_FERIADO_SITUACAO_INVALIDA,
            )
        return {
            "nome": nome,
            "abrangencia": abrangencia,
            "tipo": tipo,
            "data_feriado": data_feriado,
            "ativo": ativo,
        }

    @staticmethod
    def validar_codigo_uuid(valor: object) -> UUID:
        """Valida o UUID que identifica um tipo de feriado.

        Args:
            valor: UUID recebido pelo caso de uso.

        Returns:
            UUID normalizado.

        Raises:
            FeriadoCalendarioError: Quando o valor não representa um UUID.
        """
        try:
            return UUID(str(valor))
        except (TypeError, ValueError, AttributeError) as erro:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_UUID_INVALIDO,
                MENSAGEM_FERIADO_UUID_INVALIDO,
            ) from erro

    def validar_codigos_uuid(self, valores: object) -> list[UUID]:
        """Valida a seleção de tipos de feriado a excluir.

        Args:
            valores: Lista de UUIDs recebida pelo caso de uso.

        Returns:
            UUIDs normalizados, sem repetição e na ordem recebida.

        Raises:
            FeriadoCalendarioError: Quando a seleção está vazia, não é
                lista ou tem um valor que não é UUID.
        """
        if not isinstance(valores, list | tuple) or not valores:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_SELECAO_VAZIA,
                MENSAGEM_FERIADO_SELECAO_VAZIA,
            )
        return list(
            dict.fromkeys(self.validar_codigo_uuid(valor) for valor in valores)
        )

    @staticmethod
    def _validar_nome(valor: object) -> str:
        """Valida e normaliza o nome do tipo de feriado.

        Args:
            valor: Nome recebido pelo caso de uso.

        Returns:
            Nome sem espaços nas extremidades.

        Raises:
            FeriadoCalendarioError: Quando o nome está vazio, não é texto
                ou passa do tamanho da coluna.
        """
        nome = valor.strip() if isinstance(valor, str) else ""
        if not nome:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_NOME_INVALIDO,
                MENSAGEM_FERIADO_NOME_OBRIGATORIO,
            )
        if len(nome) > TAMANHO_MAXIMO_NOME_FERIADO:
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_NOME_INVALIDO,
                MENSAGEM_FERIADO_NOME_TAMANHO,
            )
        return nome

    @staticmethod
    def _validar_data(valor: object, tipo: int) -> date:
        """Valida a data do feriado conforme o tipo.

        Args:
            valor: Data recebida pelo caso de uso.
            tipo: Código do tipo, já validado.

        Returns:
            A data; no Fixo, com o ano 1900.

        Raises:
            FeriadoCalendarioError: Quando a data falta ou, no Fixo, cai em
                29/02.
        """
        if isinstance(valor, datetime):
            valor = valor.date()
        if not isinstance(valor, date):
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_DATA_INVALIDA,
                MENSAGEM_FERIADO_DATA_OBRIGATORIA,
            )
        if tipo != TipoFeriado.FIXO:
            return valor
        if (valor.month, valor.day) == (2, 29):
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_DATA_INVALIDA,
                MENSAGEM_FERIADO_DATA_29_FEVEREIRO,
            )
        return date(ANO_FERIADO_FIXO, valor.month, valor.day)
