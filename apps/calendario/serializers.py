"""Serializers do app calendario: validam entrada e formatam saída."""

from collections.abc import Mapping
from typing import Any

from rest_framework import serializers

from apps.calendario.constants import (
    DESCRICAO_PERIODO,
    MODALIDADES_CHOICES,
    NUMERO_PAGINA_PADRAO,
    NUMERO_REGISTROS_MAXIMO,
    NUMERO_REGISTROS_PADRAO,
    PERIODOS_CHOICES,
    TAMANHO_MAXIMO_NOME,
)


class ParametrosListagemSerializer(serializers.Serializer):
    """Valida os parâmetros de paginação da listagem."""

    numeroPagina = serializers.IntegerField(  # noqa: N815
        min_value=1,
        default=NUMERO_PAGINA_PADRAO,
        help_text="Número da página, iniciado em 1.",
    )
    numeroRegistros = serializers.IntegerField(  # noqa: N815
        min_value=1,
        max_value=NUMERO_REGISTROS_MAXIMO,
        default=NUMERO_REGISTROS_PADRAO,
        help_text="Quantidade de registros por página.",
    )


class TipoCalendarioItemSerializer(serializers.Serializer):
    """Formato de um tipo de calendário na listagem."""

    id = serializers.IntegerField()
    nome = serializers.CharField()
    anoLetivo = serializers.IntegerField(source="ano_letivo")  # noqa: N815
    periodo = serializers.ChoiceField(
        choices=PERIODOS_CHOICES,
        allow_null=True,
        help_text="Código do período do tipo de calendário.",
    )
    descricaoPeriodo = serializers.SerializerMethodField(  # noqa: N815
        method_name="obter_descricao_periodo",
        help_text="Descrição do período; vazio quando não informado.",
    )
    modalidade = serializers.ChoiceField(
        source="modalidade_id",
        choices=MODALIDADES_CHOICES,
        allow_null=True,
        help_text="Código da modalidade do tipo de calendário.",
    )
    semestre = serializers.IntegerField(allow_null=True)
    migrado = serializers.BooleanField()
    situacao = serializers.BooleanField()

    def obter_descricao_periodo(self, dados: Mapping[str, object]) -> str:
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

    possuiEventos = serializers.BooleanField(  # noqa: N815
        source="possui_eventos",
        default=False,
        help_text="Indica se o tipo de calendário possui eventos.",
    )
    criadoEm = serializers.DateTimeField(source="criado_em")  # noqa: N815
    criadoPor = serializers.CharField(  # noqa: N815
        source="criado_por",
        allow_null=True,
    )
    criadoRF = serializers.CharField(  # noqa: N815
        source="criado_rf",
        allow_null=True,
    )
    alteradoEm = serializers.DateTimeField(  # noqa: N815
        source="alterado_em",
        allow_null=True,
    )
    alteradoPor = serializers.CharField(  # noqa: N815
        source="alterado_por",
        allow_null=True,
    )
    alteradoRF = serializers.CharField(  # noqa: N815
        source="alterado_rf",
        allow_null=True,
    )


class TipoCalendarioPaginadoSerializer(serializers.Serializer):
    """Formato da listagem paginada de tipos de calendário."""

    items = TipoCalendarioItemSerializer(many=True)
    totalPaginas = serializers.IntegerField(  # noqa: N815
        min_value=0,
        help_text="Quantidade total de páginas.",
    )
    totalRegistros = serializers.IntegerField(  # noqa: N815
        min_value=0,
        help_text="Quantidade total de registros.",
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

    anoLetivo = serializers.IntegerField(  # noqa: N815
        source="ano_letivo",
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
    modalidade = serializers.ChoiceField(
        source="modalidade_id",
        choices=MODALIDADES_CHOICES,
        error_messages=_mensagens_erro(
            "A Modalidade é obrigatória.",
            invalid_choice="A Modalidade informada é inválida.",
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
        help_text="Semestre, obrigatório somente para EJA e CELP.",
    )
