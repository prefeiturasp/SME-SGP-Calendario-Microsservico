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
from apps.core.constants import ModalidadePedagogica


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
        choices=[modalidade.value for modalidade in ModalidadePedagogica],
        required=False,
    )
    periodo = serializers.ChoiceField(choices=PERIODOS_CHOICES, required=False)
    nome = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=TAMANHO_MAXIMO_NOME,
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
