"""Serializers do app core."""

from rest_framework import serializers


class FiltroPaginacaoSerializer(serializers.Serializer):
    """Formato genérico de um filtro de paginação."""

    tamanho_pagina = serializers.IntegerField(
        required=False,
        min_value=1,
        default=10,
        help_text="Quantidade máxima de itens da página.",
    )
    pagina_atual = serializers.IntegerField(
        required=False,
        min_value=0,
        default=0,
        help_text="Número da página atual.",
    )


class RespostaPaginadaSerializer(serializers.Serializer):
    """Formato genérico de uma resposta paginada."""

    itens = serializers.ListField(
        help_text="Itens correspondentes à página atual."
    )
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


class HealthSerializer(serializers.Serializer):
    """Formato da resposta do endpoint de health."""

    status = serializers.CharField(help_text="Situação do serviço.")


class ErroSerializer(serializers.Serializer):
    """Formato das respostas de erro da API."""

    codigo = serializers.CharField(help_text="Código do erro.")
    mensagens = serializers.ListField(
        child=serializers.CharField(),
        help_text="Mensagens do erro para exibir ao usuário.",
    )
