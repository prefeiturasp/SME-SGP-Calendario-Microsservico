"""Serializers do app abrangencia: validam a resposta do MS-Abrangência."""

from rest_framework import serializers

from apps.abrangencia.constants import TipoNivelAcesso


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
