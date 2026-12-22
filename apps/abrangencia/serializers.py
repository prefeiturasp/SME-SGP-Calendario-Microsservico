"""Serializers do app abrangencia: validam a resposta do MS-Abrangência."""

from rest_framework import serializers

from apps.abrangencia.constants import TipoNivelAcesso
from apps.calendario.constants import (
    NUMERO_PAGINA_PADRAO,
    NUMERO_REGISTROS_MAXIMO,
    NUMERO_REGISTROS_PADRAO,
    PERIODOS_CHOICES,
    TAMANHO_MAXIMO_NOME,
)
from apps.calendario.serializers import TipoCalendarioItemSerializer
from apps.core.constants import ModalidadePedagogica

MODALIDADES_PEDAGOGICAS_CHOICES = (
    (ModalidadePedagogica.EDUCACAO_INFANTIL, "Educação Infantil"),
    (
        ModalidadePedagogica.EDUCACAO_DE_JOVENS_E_ADULTOS,
        "Educação de Jovens e Adultos",
    ),
    (ModalidadePedagogica.CIEJA, "CIEJA"),
    (ModalidadePedagogica.ENSINO_FUNDAMENTAL, "Ensino Fundamental"),
    (ModalidadePedagogica.ENSINO_MEDIO, "Ensino Médio"),
    (ModalidadePedagogica.CMCT, "CMCT"),
    (ModalidadePedagogica.MOVA, "MOVA"),
    (ModalidadePedagogica.ETEC, "ETEC"),
    (ModalidadePedagogica.CELP, "CELP"),
)


class FiltroAnosLetivosSerializer(serializers.Serializer):
    """Valida os filtros da consulta de anos letivos por abrangência."""

    considera_historico = serializers.BooleanField(
        required=False, default=False
    )
    ano_minimo = serializers.IntegerField(required=False, min_value=1)


class FiltroDresSerializer(serializers.Serializer):
    """Valida os filtros da consulta de DREs por abrangência."""

    considera_historico = serializers.BooleanField(
        required=False, default=False
    )
    modalidade = serializers.IntegerField(required=False)
    periodo = serializers.IntegerField(required=False)
    ano_letivo = serializers.IntegerField(required=False)
    filtro = serializers.CharField(required=False)


class FiltroUesSerializer(FiltroDresSerializer):
    """Valida os filtros da consulta de UEs por DRE e abrangência."""

    anos_turma = serializers.ListField(
        child=serializers.IntegerField(), required=False
    )
    considera_novas_ues = serializers.BooleanField(
        required=False, default=False
    )
    filtrar_tipo_escola_por_ano_letivo = serializers.BooleanField(
        required=False, default=False
    )


class FiltroCalendariosSerializer(serializers.Serializer):
    """Valida os filtros da consulta de calendários por abrangência."""

    ano_letivo = serializers.IntegerField(min_value=1, required=False)
    pagina_atual = serializers.IntegerField(
        min_value=1, default=NUMERO_PAGINA_PADRAO
    )
    tamanho_pagina = serializers.IntegerField(
        min_value=1,
        max_value=NUMERO_REGISTROS_MAXIMO,
        default=NUMERO_REGISTROS_PADRAO,
    )
    modalidade = serializers.ChoiceField(
        choices=MODALIDADES_PEDAGOGICAS_CHOICES,
        required=False,
        help_text="Modalidade pedagógica conforme os códigos do legado.",
    )
    periodo = serializers.ChoiceField(choices=PERIODOS_CHOICES, required=False)
    nome = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=TAMANHO_MAXIMO_NOME,
    )


class TipoCalendarioAbrangenciaItemSerializer(TipoCalendarioItemSerializer):
    """Apresenta o calendário com o ano letivo antes do nome."""

    def to_representation(self, instance: object) -> dict[str, object]:
        """Compõe o nome no mesmo formato da descrição legada.

        Args:
            instance: Tipo de calendário devolvido pelo service.

        Returns:
            Dados com o nome no formato ``ano letivo - nome``.
        """
        dados = super().to_representation(instance)
        dados["nome"] = f"{dados['ano_letivo']} - {dados['nome']}"
        return dados


class CalendariosAbrangenciaRespostaSerializer(serializers.Serializer):
    """Documenta a página de calendários disponíveis ao perfil."""

    itens = TipoCalendarioAbrangenciaItemSerializer(many=True)
    tamanho_pagina = serializers.IntegerField(
        min_value=0,
        help_text="Quantidade máxima de itens da página.",
    )
    total_itens = serializers.IntegerField(
        min_value=0,
        help_text="Quantidade total de itens encontrados.",
    )
    pagina_atual = serializers.IntegerField(
        min_value=0,
        help_text="Número da página atual.",
    )


class UeAbrangenciaSerializer(serializers.Serializer):
    """Par de DRE e UE que o perfil alcança."""

    dre_codigo = serializers.CharField()
    ue_codigo = serializers.CharField()


class NivelAcessoVigenteSerializer(serializers.Serializer):
    """Nível de acesso vigente do perfil, com as DREs e UEs alcançadas."""

    tipo = serializers.ChoiceField(
        choices=[nivel.value for nivel in TipoNivelAcesso]
    )
    dres = serializers.ListField(child=serializers.CharField())
    ues = UeAbrangenciaSerializer(many=True)


class ModalidadeAbrangenciaSerializer(serializers.Serializer):
    """Modalidade disponível na abrangência do perfil."""

    descricao = serializers.CharField()
    id = serializers.IntegerField()


class DreAbrangenciaSerializer(serializers.Serializer):
    """DRE disponível na abrangência do perfil."""

    abreviacao = serializers.CharField(allow_null=True)
    codigo = serializers.CharField(allow_null=True)
    nome = serializers.CharField(allow_null=True)
    id = serializers.IntegerField()


class UeConsultaAbrangenciaSerializer(serializers.Serializer):
    """UE disponível na abrangência do perfil."""

    codigo = serializers.CharField(allow_null=True)
    id = serializers.IntegerField()
    nome = serializers.CharField()

    def get_fields(self) -> dict[str, serializers.Field]:
        """Inclui os campos camelCase preservados do contrato externo.

        Returns:
            Campos declarados e os campos camelCase exigidos para uma UE.
        """
        campos = super().get_fields()
        campos["nomeSimples"] = serializers.CharField()
        campos["tipoEscola"] = serializers.IntegerField()
        campos["ehInfantil"] = serializers.BooleanField()
        return campos
