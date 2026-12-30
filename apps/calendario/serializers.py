"""Serializers do app calendario: validam entrada e formatam saída."""

from collections.abc import Mapping
from datetime import date
from typing import Any, cast

from rest_framework import serializers

from apps.calendario.constants import (
    ABRANGENCIAS_FERIADO_CHOICES,
    DESCRICAO_PERIODO,
    NUMERO_PAGINA_PADRAO,
    NUMERO_REGISTROS_MAXIMO,
    NUMERO_REGISTROS_PADRAO,
    PERIODOS_CHOICES,
    TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
    TAMANHO_MAXIMO_NOME,
    TAMANHO_MAXIMO_NOME_FERIADO,
    TIPOS_FERIADO_CHOICES,
)
from apps.calendario.erros import (
    MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
    MENSAGEM_FERIADO_DATA_FORMATO,
    MENSAGEM_FERIADO_DATA_OBRIGATORIA,
    MENSAGEM_FERIADO_NOME_OBRIGATORIO,
    MENSAGEM_FERIADO_NOME_TAMANHO,
    MENSAGEM_FERIADO_SELECAO_VAZIA,
    MENSAGEM_FERIADO_SITUACAO_INVALIDA,
    MENSAGEM_FERIADO_TIPO_INVALIDO,
    MENSAGEM_FERIADO_UUID_INVALIDO,
)
from apps.core.serializers import ErroSerializer
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre


class PeriodoEscolarEntradaSerializer(serializers.Serializer):
    """Campos de entrada de um bimestre."""

    bimestre = serializers.IntegerField()
    periodo_inicio = serializers.DateField(input_formats=["iso-8601"])
    periodo_fim = serializers.DateField(input_formats=["iso-8601"])


class PeriodosEscolaresEntradaSerializer(serializers.Serializer):
    """Entrada para cadastro e alteração dos bimestres."""

    periodos = PeriodoEscolarEntradaSerializer(many=True, allow_empty=True)

    def obter_bimestres(self) -> list[Bimestre]:
        """Retorna os bimestres a partir dos dados validados."""
        return [
            Bimestre(
                cast(int, item["bimestre"]),
                cast(date, item["periodo_inicio"]),
                cast(date, item["periodo_fim"]),
            )
            for item in self.validated_data["periodos"]
        ]


class PeriodoEscolarSaidaSerializer(serializers.Serializer):
    """Dados de um bimestre, com datas nulas quando não há cadastro."""

    codigo_uuid = serializers.UUIDField(allow_null=True)
    bimestre = serializers.IntegerField()
    periodo_inicio = serializers.DateField(allow_null=True)
    periodo_fim = serializers.DateField(allow_null=True)


class PeriodosEscolaresSaidaSerializer(serializers.Serializer):
    """Dados dos bimestres e auditoria do calendário."""

    tipo_calendario = serializers.UUIDField()
    ano_letivo = serializers.IntegerField()
    quantidade_bimestres = serializers.IntegerField()
    cadastrado = serializers.BooleanField()
    periodos = PeriodoEscolarSaidaSerializer(many=True)
    criado_em = serializers.DateTimeField(allow_null=True)
    criado_por = serializers.CharField(allow_null=True)
    criado_rf = serializers.CharField(allow_null=True)
    alterado_em = serializers.DateTimeField(allow_null=True)
    alterado_por = serializers.CharField(allow_null=True)
    alterado_rf = serializers.CharField(allow_null=True)


class ViolacaoPeriodoEscolarSerializer(serializers.Serializer):
    """Erro de validação com indicação do bimestre e do campo."""

    codigo = serializers.CharField()
    mensagem = serializers.CharField()
    bimestre = serializers.IntegerField(allow_null=True)
    campo = serializers.CharField(allow_null=True)
    bimestre_relacionado = serializers.IntegerField(allow_null=True)


class ErroPeriodoEscolarSerializer(ErroSerializer):
    """Resposta de erro com os detalhes da validação."""

    detalhes = ViolacaoPeriodoEscolarSerializer(many=True, required=False)


class ParametrosListagemSerializer(serializers.Serializer):
    """Valida os parâmetros de paginação da listagem."""

    pagina_atual = serializers.IntegerField(
        min_value=1,
        default=NUMERO_PAGINA_PADRAO,
        help_text="Número da página, iniciado em 1.",
    )
    tamanho_pagina = serializers.IntegerField(
        min_value=1,
        max_value=NUMERO_REGISTROS_MAXIMO,
        default=NUMERO_REGISTROS_PADRAO,
        help_text="Quantidade de registros por página.",
    )


class TipoCalendarioItemSerializer(serializers.Serializer):
    """Campos de um tipo de calendário na listagem."""

    codigo_uuid = serializers.UUIDField(
        help_text="Código do tipo de calendário."
    )
    nome = serializers.CharField()
    ano_letivo = serializers.IntegerField()
    periodo = serializers.ChoiceField(
        choices=PERIODOS_CHOICES,
        allow_null=True,
        help_text="Código do período do tipo de calendário.",
    )
    descricao_periodo = serializers.SerializerMethodField(
        help_text="Descrição do período; vazio quando não informado.",
    )
    modalidade = serializers.UUIDField(
        source="modalidade_codigo_uuid",
        allow_null=True,
        help_text="Código da modalidade do tipo de calendário.",
    )
    semestre = serializers.IntegerField(allow_null=True)
    migrado = serializers.BooleanField()
    situacao = serializers.BooleanField()

    def get_descricao_periodo(self, dados: Mapping[str, object]) -> str:
        """Descreve o período do tipo de calendário.

        Args:
            dados: Tipo de calendário devolvido pelo service.

        Returns:
            ``Anual``, ``Semestral`` ou vazio para período nulo ou
            desconhecido.
        """
        periodo = dados.get("periodo")
        if not isinstance(periodo, int):
            return ""
        return DESCRICAO_PERIODO.get(periodo, "")


class TipoCalendarioDetalheSerializer(TipoCalendarioItemSerializer):
    """Formato completo de um tipo de calendário, com a auditoria."""

    possui_eventos = serializers.BooleanField(
        default=False,
        help_text="Indica se o tipo de calendário possui eventos.",
    )
    criado_em = serializers.DateTimeField()
    criado_por = serializers.CharField(allow_null=True)
    criado_rf = serializers.CharField(allow_null=True)
    alterado_em = serializers.DateTimeField(allow_null=True)
    alterado_por = serializers.CharField(allow_null=True)
    alterado_rf = serializers.CharField(allow_null=True)


class ModalidadeItemSerializer(serializers.Serializer):
    """Campos de uma modalidade de ensino na listagem."""

    descricao = serializers.CharField(
        allow_null=True,
        help_text="Descrição da modalidade de ensino.",
    )
    codigo_uuid = serializers.UUIDField(help_text="Código da modalidade.")
    exigir_semestre = serializers.BooleanField(
        allow_null=True,
        help_text="Indica se o tipo de calendário exige semestre.",
    )


def _mensagens_erro(obrigatorio: str, **outras: str) -> dict[str, Any]:
    """Monta as mensagens de erro de um campo do cadastro.

    Args:
        obrigatorio: Mensagem para o campo ausente, nulo ou vazio.
        **outras: Mensagens dos demais erros, pela chave usada no DRF.

    Returns:
        Mensagens no formato do ``error_messages`` do DRF.
    """
    return {
        "required": obrigatorio,
        "null": obrigatorio,
        "blank": obrigatorio,
        **outras,
    }


class TipoCalendarioCadastroSerializer(serializers.Serializer):
    """Valida os dados de cadastro e de edição de um tipo de calendário."""

    ano_letivo = serializers.IntegerField(
        error_messages=_mensagens_erro(
            "O campo Ano Letivo é obrigatório",
            invalid="O campo Ano Letivo deve ser um número inteiro.",
        ),
        help_text="Ano letivo do tipo de calendário.",
    )
    nome = serializers.CharField(
        max_length=TAMANHO_MAXIMO_NOME,
        error_messages=_mensagens_erro(
            "O campo Nome do Calendário é obrigatório",
            max_length=(
                "O Nome do Calendário deve conter no máximo 50 caracteres."
            ),
        ),
        help_text="Nome do tipo de calendário, com até 50 caracteres.",
    )
    modalidade = serializers.UUIDField(
        error_messages=_mensagens_erro(
            "A Modalidade é obrigatória.",
            invalid="A Modalidade informada é inválida.",
        ),
        help_text="Código da modalidade do tipo de calendário.",
    )
    periodo = serializers.ChoiceField(
        choices=PERIODOS_CHOICES,
        error_messages=_mensagens_erro(
            "O Período é obrigatório.",
            invalid_choice="O Período informado é inválido.",
        ),
        help_text="Código do período do tipo de calendário.",
    )
    situacao = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Situação é obrigatório",
            invalid="O campo Situação deve ser verdadeiro ou falso.",
        ),
        help_text="Indica se o tipo de calendário está ativo.",
    )
    semestre = serializers.IntegerField(
        allow_null=True,
        default=None,
        min_value=1,
        max_value=2,
        error_messages={
            "invalid": "O Semestre deve ser um número inteiro.",
            "min_value": "O Semestre deve ser 1 ou 2.",
            "max_value": "O Semestre deve ser 1 ou 2.",
        },
        help_text="Semestre, obrigatório conforme a modalidade.",
    )


class TipoCalendarioExcluirSerializer(serializers.Serializer):
    """Valida a lista de tipos de calendário para exclusão."""

    codigos_uuid = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
        max_length=TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
        help_text=(
            "Lista de códigos UUID dos tipos de calendário a excluir "
            f"(máximo de {TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE})."
        ),
        required=True,
    )


_AJUDA_ABRANGENCIA_FERIADO = "1 Nacional, 2 Estadual, 3 Municipal."
_AJUDA_TIPO_FERIADO = "1 Fixo, 2 Móvel."


class FeriadoCalendarioItemSerializer(serializers.Serializer):
    """Campos de um tipo de feriado na listagem."""

    codigo_uuid = serializers.UUIDField(help_text="Código do tipo de feriado.")
    nome = serializers.CharField()
    abrangencia = serializers.ChoiceField(
        choices=ABRANGENCIAS_FERIADO_CHOICES,
        help_text=_AJUDA_ABRANGENCIA_FERIADO,
    )
    tipo = serializers.ChoiceField(
        choices=TIPOS_FERIADO_CHOICES,
        help_text=_AJUDA_TIPO_FERIADO,
    )


class FeriadoCalendarioDetalheSerializer(FeriadoCalendarioItemSerializer):
    """Formato completo de um tipo de feriado, com o vínculo e a auditoria."""

    data_feriado = serializers.DateField(
        help_text="No Fixo, o ano é sempre 1900 (convenção do legado)."
    )
    ativo = serializers.BooleanField()
    possui_eventos = serializers.BooleanField(
        help_text=(
            "Indica evento vinculado. Com vínculo, o tipo de feriado não "
            "pode ser alterado nem excluído."
        )
    )
    criado_em = serializers.DateTimeField()
    criado_por = serializers.CharField(allow_null=True)
    criado_rf = serializers.CharField(allow_null=True)
    alterado_em = serializers.DateTimeField(allow_null=True)
    alterado_por = serializers.CharField(allow_null=True)
    alterado_rf = serializers.CharField(allow_null=True)


class FeriadoCalendarioCadastroSerializer(serializers.Serializer):
    """Valida os dados de cadastro e de alteração de um tipo de feriado."""

    nome = serializers.CharField(
        max_length=TAMANHO_MAXIMO_NOME_FERIADO,
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_NOME_OBRIGATORIO,
            max_length=MENSAGEM_FERIADO_NOME_TAMANHO,
        ),
        help_text="Nome do feriado, com até 50 caracteres.",
    )
    abrangencia = serializers.ChoiceField(
        choices=ABRANGENCIAS_FERIADO_CHOICES,
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
            invalid_choice=MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
        ),
        help_text=_AJUDA_ABRANGENCIA_FERIADO,
    )
    tipo = serializers.ChoiceField(
        choices=TIPOS_FERIADO_CHOICES,
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_TIPO_INVALIDO,
            invalid_choice=MENSAGEM_FERIADO_TIPO_INVALIDO,
        ),
        help_text=_AJUDA_TIPO_FERIADO,
    )
    data_feriado = serializers.DateField(
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_DATA_OBRIGATORIA,
            invalid=MENSAGEM_FERIADO_DATA_FORMATO,
        ),
        help_text=(
            "Data do feriado (AAAA-MM-DD). No Fixo vale só dia e mês, "
            "gravados no ano 1900; no Móvel vale a data completa."
        ),
    )
    ativo = serializers.BooleanField(
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_SITUACAO_INVALIDA,
            invalid=MENSAGEM_FERIADO_SITUACAO_INVALIDA,
        ),
        help_text="Situação: ativo ou inativo.",
    )


class FiltroFeriadoCalendarioSerializer(serializers.Serializer):
    """Filtros da listagem de tipos de feriado, recebidos na query."""

    nome = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=TAMANHO_MAXIMO_NOME_FERIADO,
        error_messages={"max_length": MENSAGEM_FERIADO_NOME_TAMANHO},
        help_text="Parte do nome, sem diferenciar maiúsculas.",
    )
    abrangencia = serializers.ChoiceField(
        choices=ABRANGENCIAS_FERIADO_CHOICES,
        required=False,
        error_messages={
            "invalid_choice": MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA
        },
        help_text=_AJUDA_ABRANGENCIA_FERIADO,
    )
    tipo = serializers.ChoiceField(
        choices=TIPOS_FERIADO_CHOICES,
        required=False,
        error_messages={"invalid_choice": MENSAGEM_FERIADO_TIPO_INVALIDO},
        help_text=_AJUDA_TIPO_FERIADO,
    )


class ExclusaoLoteFeriadoCalendarioSerializer(serializers.Serializer):
    """Códigos dos tipos de feriado a excluir de uma vez."""

    codigos_uuid = serializers.ListField(
        child=serializers.UUIDField(
            error_messages={"invalid": MENSAGEM_FERIADO_UUID_INVALIDO},
        ),
        allow_empty=False,
        error_messages=_mensagens_erro(
            MENSAGEM_FERIADO_SELECAO_VAZIA,
            empty=MENSAGEM_FERIADO_SELECAO_VAZIA,
            not_a_list=MENSAGEM_FERIADO_SELECAO_VAZIA,
        ),
        help_text=(
            "Códigos a excluir. Se algum for recusado, nenhum é excluído."
        ),
    )


class DiasLetivosSerializer(serializers.Serializer):
    """Total de dias letivos de um calendário."""

    dias = serializers.IntegerField(help_text="Total de dias letivos.")
    esta_abaixo_permitido = serializers.BooleanField(
        help_text="Se faltam dias para o mínimo do calendário."
    )
