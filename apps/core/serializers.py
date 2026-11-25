"""Serializers do app core."""

from rest_framework import serializers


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
    """Detalhe de um erro de validação ou de regra de negócio."""

    codigo = serializers.CharField(help_text="Código do erro.")
    mensagem = serializers.CharField(help_text="Texto do erro.")
    campo = serializers.CharField(
        required=False,
        allow_null=True,
        help_text="Campo que causou o erro, quando se aplica.",
    )
    datas = serializers.ListField(
        child=serializers.DateField(),
        required=False,
        help_text="Dias recusados, quando se aplica.",
    )


class RespostaErroSerializer(serializers.Serializer):
    """Formato padrão das respostas de erro da API."""

    codigo = serializers.CharField(help_text="Código do erro.")
    mensagem = serializers.CharField(help_text="Texto do erro.")
    erros = ErroSerializer(
        many=True, help_text="Erros detalhados; pode ser vazio."
    )
