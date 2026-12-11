"""Serializers do app fechamento."""

# O contrato legado de períodos de fechamento usa nomes em camelCase.
# ruff: noqa: N815

from typing import Any

from rest_framework import serializers

from apps.calendario.constants import TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE
from apps.core.serializers import FiltroPaginacaoSerializer
from apps.fechamento.constants import TAMANHO_MAXIMO_CODIGO_EOL, Abrangencia


class ListaComErroUnicoField(serializers.ListField):
    """Lista que informa um único erro quando algum item é inválido.

    Assim o erro sai com o nome do campo, sem a posição de cada item.
    """

    default_error_messages = {"item_invalido": "Há itens inválidos."}

    def run_child_validation(self, data: list[Any]) -> list[Any]:
        """Valida os itens e troca os erros por item pelo erro único.

        Args:
            data: Itens recebidos.

        Returns:
            Itens convertidos.

        Raises:
            ValidationError: Com a mensagem ``item_invalido``.
        """
        try:
            return list(super().run_child_validation(data))
        except serializers.ValidationError:
            self.fail("item_invalido")


class FiltroListagemSerializer(FiltroPaginacaoSerializer):
    """Critérios de busca da lista de reaberturas, com a paginação."""

    tipo_calendario_uuid = serializers.UUIDField(
        help_text="Código UUID do tipo de calendário."
    )
    dre_codigo = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Código da DRE; ausente ou vazio lista as de toda a rede.",
    )
    ue_codigo = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text=(
            "Código da UE; ausente ou vazio lista as da DRE. Exige a DRE."
        ),
    )


class ReaberturaItemSerializer(serializers.Serializer):
    """Reabertura na lista."""

    codigo_uuid = serializers.UUIDField(help_text="Código UUID da reabertura.")
    descricao = serializers.CharField(
        allow_null=True, help_text="Descrição da reabertura."
    )
    data_inicio = serializers.DateField(
        allow_null=True, help_text="Início, no formato AAAA-MM-DD."
    )
    data_fim = serializers.DateField(
        allow_null=True, help_text="Fim, no formato AAAA-MM-DD."
    )
    bimestres = serializers.ListField(
        child=serializers.IntegerField(),
        help_text="Bimestres reabertos, em ordem crescente.",
    )
    quantidade_bimestres_calendario = serializers.IntegerField(
        help_text="Quantidade de bimestres do calendário."
    )


class ReaberturaPaginadaSerializer(serializers.Serializer):
    """Página de reaberturas."""

    itens = ReaberturaItemSerializer(
        many=True, help_text="Reaberturas da página atual."
    )
    tamanho_pagina = serializers.IntegerField(
        help_text="Quantidade máxima de itens da página."
    )
    total_itens = serializers.IntegerField(
        help_text="Quantidade total de reaberturas encontradas."
    )
    pagina_atual = serializers.IntegerField(
        help_text="Número da página atual, iniciado em 1."
    )


class ReaberturaDetalheSerializer(ReaberturaItemSerializer):
    """Dados completos de uma reabertura."""

    tipo_calendario_uuid = serializers.UUIDField(
        help_text="Código UUID do tipo de calendário."
    )
    dre_codigo = serializers.CharField(
        allow_null=True, help_text="Código da DRE; nulo vale toda a rede."
    )
    ue_codigo = serializers.CharField(
        allow_null=True, help_text="Código da UE; nulo vale todas as UEs."
    )
    abrangencia = serializers.ChoiceField(
        choices=[item.value for item in Abrangencia],
        help_text="REDE sem DRE, DRE com DRE e sem UE, UE com ambas.",
    )
    criado_em = serializers.DateTimeField(
        allow_null=True, help_text="Data e hora da criação."
    )
    criado_por = serializers.CharField(
        allow_null=True, help_text="Nome de quem criou."
    )
    criado_rf = serializers.CharField(
        allow_null=True, help_text="RF de quem criou."
    )
    alterado_em = serializers.DateTimeField(
        allow_null=True, help_text="Data e hora da última alteração."
    )
    alterado_por = serializers.CharField(
        allow_null=True, help_text="Nome de quem alterou por último."
    )
    alterado_rf = serializers.CharField(
        allow_null=True, help_text="RF de quem alterou por último."
    )


class ReaberturaEntradaSerializer(serializers.Serializer):
    """Dados para cadastrar ou alterar uma reabertura."""

    tipo_calendario_uuid = serializers.UUIDField(
        help_text=(
            "Código UUID do tipo de calendário. Na alteração, deve ser o "
            "calendário atual da reabertura."
        )
    )
    dre_codigo = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=TAMANHO_MAXIMO_CODIGO_EOL,
        help_text="Código da DRE; ausente, nulo ou vazio vale toda a rede.",
    )
    ue_codigo = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=TAMANHO_MAXIMO_CODIGO_EOL,
        help_text=(
            "Código da UE; ausente, nulo ou vazio vale todas as UEs da "
            "DRE. Exige a DRE."
        ),
    )
    descricao = serializers.CharField(help_text="Descrição da reabertura.")
    data_inicio = serializers.DateField(
        help_text="Primeiro dia, no formato AAAA-MM-DD."
    )
    data_fim = serializers.DateField(
        help_text="Último dia, no formato AAAA-MM-DD; pode ser o início."
    )
    bimestres = ListaComErroUnicoField(
        child=serializers.IntegerField(),
        error_messages={
            "item_invalido": "Informe os bimestres como números inteiros."
        },
        help_text=(
            "Bimestres a reabrir, sem repetição, entre 1 e a quantidade "
            "de bimestres do calendário."
        ),
    )


class ExclusaoReaberturasSerializer(serializers.Serializer):
    """Reaberturas a excluir."""

    codigos_uuid = ListaComErroUnicoField(
        child=serializers.UUIDField(),
        error_messages={"item_invalido": "Informe códigos UUID válidos."},
        allow_empty=False,
        max_length=TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
        help_text=(
            "Códigos UUID das reaberturas a excluir "
            f"(máximo de {TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE})."
        ),
    )


class ParametrosPeriodoFechamentoSerializer(serializers.Serializer):
    """Parâmetros compatíveis com a consulta do legado."""

    tipoCalendarioId = serializers.UUIDField(
        help_text="UUID público do tipo de calendário."
    )
    aplicacao = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        help_text="1-SGP, 2-Sondagem Aplicação, 3-Sondagem Digitação.",
    )


class FechamentoBimestreEntradaSerializer(serializers.Serializer):
    """Datas de abertura e fechamento recebidas da tela legada."""

    id = serializers.IntegerField(required=False, min_value=0)
    bimestre = serializers.IntegerField(required=False, min_value=1)
    periodoEscolarId = serializers.IntegerField(min_value=1)
    inicioDoFechamento = serializers.DateTimeField()
    finalDoFechamento = serializers.DateTimeField()


class PeriodoFechamentoEntradaSerializer(serializers.Serializer):
    """Corpo legado usado para cadastrar ou alterar um fechamento."""

    id = serializers.IntegerField(required=False, min_value=0)
    dreId = serializers.IntegerField(required=False, allow_null=True)
    tipoCalendarioId = serializers.UUIDField(
        help_text="UUID público do tipo de calendário."
    )
    ueId = serializers.IntegerField(required=False, allow_null=True)
    fechamentosBimestres = FechamentoBimestreEntradaSerializer(
        many=True,
        allow_empty=False,
    )
    confirmouAlteracaoHierarquica = serializers.BooleanField(
        required=False,
        default=False,
    )
    ehRegistroExistente = serializers.BooleanField(required=False)
    migrado = serializers.BooleanField(required=False, default=False)
    aplicacao = serializers.IntegerField(required=False, allow_null=True)


class TipoCalendarioFechamentoSerializer(serializers.Serializer):
    """Calendário associado ao período escolar."""

    id = serializers.IntegerField()
    codigoUuid = serializers.UUIDField()
    anoLetivo = serializers.IntegerField()
    nome = serializers.CharField()
    periodo = serializers.IntegerField(allow_null=True)
    modalidade = serializers.UUIDField(allow_null=True)
    semestre = serializers.IntegerField(allow_null=True)
    situacao = serializers.BooleanField()
    migrado = serializers.BooleanField()
    criadoEm = serializers.DateTimeField(allow_null=True)
    criadoPor = serializers.CharField(allow_null=True)
    criadoRF = serializers.CharField(allow_null=True)
    alteradoEm = serializers.DateTimeField(allow_null=True)
    alteradoPor = serializers.CharField(allow_null=True)
    alteradoRF = serializers.CharField(allow_null=True)


class PeriodoEscolarFechamentoSerializer(serializers.Serializer):
    """Período escolar associado ao fechamento."""

    id = serializers.IntegerField()
    codigoUuid = serializers.UUIDField(allow_null=True)
    bimestre = serializers.IntegerField()
    periodoInicio = serializers.DateTimeField()
    periodoFim = serializers.DateTimeField()
    tipoCalendarioId = serializers.UUIDField()
    tipoCalendario = TipoCalendarioFechamentoSerializer()
    criadoEm = serializers.DateTimeField(allow_null=True)
    criadoPor = serializers.CharField(allow_null=True)
    criadoRF = serializers.CharField(allow_null=True)
    alteradoEm = serializers.DateTimeField(allow_null=True)
    alteradoPor = serializers.CharField(allow_null=True)
    alteradoRF = serializers.CharField(allow_null=True)


class FechamentoBimestreSerializer(serializers.Serializer):
    """Datas de fechamento de um bimestre."""

    id = serializers.IntegerField()
    bimestre = serializers.IntegerField()
    periodoEscolarId = serializers.IntegerField()
    inicioDoFechamento = serializers.DateTimeField()
    finalDoFechamento = serializers.DateTimeField()
    inicioMinimo = serializers.DateTimeField()
    finalMaximo = serializers.DateTimeField()
    periodoEscolar = PeriodoEscolarFechamentoSerializer()
    criadoEm = serializers.DateTimeField(allow_null=True)
    criadoPor = serializers.CharField(allow_null=True)
    criadoRF = serializers.CharField(allow_null=True)
    alteradoEm = serializers.DateTimeField(allow_null=True)
    alteradoPor = serializers.CharField(allow_null=True)
    alteradoRF = serializers.CharField(allow_null=True)


class PeriodoFechamentoSaidaSerializer(serializers.Serializer):
    """Resposta compatível com a tela legada de fechamento e abertura."""

    id = serializers.IntegerField()
    dreId = serializers.IntegerField(allow_null=True)
    tipoCalendarioId = serializers.UUIDField()
    ueId = serializers.IntegerField(allow_null=True)
    fechamentosBimestres = FechamentoBimestreSerializer(many=True)
    confirmouAlteracaoHierarquica = serializers.BooleanField()
    ehRegistroExistente = serializers.BooleanField()
    migrado = serializers.BooleanField()
    aplicacao = serializers.IntegerField()
    criadoEm = serializers.DateTimeField(allow_null=True)
    criadoPor = serializers.CharField(allow_null=True)
    criadoRF = serializers.CharField(allow_null=True)
    alteradoEm = serializers.DateTimeField(allow_null=True)
    alteradoPor = serializers.CharField(allow_null=True)
    alteradoRF = serializers.CharField(allow_null=True)
