"""Serializers do app calendario: validam entrada e formatam saída."""

from collections.abc import Mapping

from rest_framework import serializers

from apps.calendario.constants import (
    DESCRICAO_PERIODO,
    MODALIDADES_CHOICES,
    NUMERO_PAGINA_PADRAO,
    NUMERO_REGISTROS_MAXIMO,
    NUMERO_REGISTROS_PADRAO,
    PERIODOS_CHOICES,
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
