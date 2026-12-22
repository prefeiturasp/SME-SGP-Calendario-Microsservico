"""Validação das respostas do MS Institucional."""

from rest_framework import serializers


class DreRespostaSerializer(serializers.Serializer):
    """Valida uma DRE devolvida pelo MS Institucional."""

    def get_fields(self) -> dict[str, serializers.Field]:
        """Declara os campos camelCase do contrato externo."""
        campos = super().get_fields()
        campos["codigoDRE"] = serializers.CharField()
        campos["nomeDRE"] = serializers.CharField()
        campos["siglaDRE"] = serializers.CharField()
        return campos


class UeRespostaSerializer(serializers.Serializer):
    """Valida uma unidade escolar devolvida pelo MS Institucional."""

    def get_fields(self) -> dict[str, serializers.Field]:
        """Declara os campos camelCase do contrato externo."""
        campos = super().get_fields()
        campos["codigoEscola"] = serializers.CharField()
        campos["nomeEscola"] = serializers.CharField()
        campos["codigoDRE"] = serializers.CharField()
        campos["nomeDRE"] = serializers.CharField()
        campos["siglaDRE"] = serializers.CharField()
        campos["tipoEscola"] = serializers.CharField()
        campos["siglaTipoEscola"] = serializers.CharField()
        campos["codigoTipoEscola"] = serializers.IntegerField()
        campos["tipoEscolaId"] = serializers.IntegerField(allow_null=True)
        campos["tipoUnidadeId"] = serializers.IntegerField(allow_null=True)
        campos["subprefeituraId"] = serializers.IntegerField(allow_null=True)
        campos["dreId"] = serializers.CharField()
        campos["codigoIntegracao"] = serializers.CharField(allow_null=True)
        return campos
