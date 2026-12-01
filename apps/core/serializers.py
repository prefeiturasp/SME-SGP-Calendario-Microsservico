"""Serializers do app core."""

from typing import Final

from rest_framework import serializers

from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
)

AJUDA_CODIGO_ERRO: Final = "Código do erro."


class FiltroPaginacaoSerializer(serializers.Serializer):
    """Formato genérico de um filtro de paginação."""

    tamanho_pagina = serializers.IntegerField(
        min_value=1,
        max_value=QUANTIDADE_REGISTROS_MAXIMO,
        default=QUANTIDADE_REGISTROS_PADRAO,
        help_text="Quantidade de registros por página.",
    )
    pagina_atual = serializers.IntegerField(
        min_value=1,
        default=PAGINA_PADRAO_PAGINACAO,
        help_text="Número da página, inciado em 1.",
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

    codigo = serializers.CharField(help_text=AJUDA_CODIGO_ERRO)
    mensagens = serializers.ListField(
        child=serializers.CharField(),
        help_text="Mensagens do erro para exibir ao usuário.",
    )


class ErroDetalheSerializer(serializers.Serializer):
    """Detalhe de um erro de validação ou de regra de negócio."""

    codigo = serializers.CharField(help_text=AJUDA_CODIGO_ERRO)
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
    """Formato das respostas de erro com detalhamento por campo."""

    codigo = serializers.CharField(help_text=AJUDA_CODIGO_ERRO)
    mensagem = serializers.CharField(help_text="Texto do erro.")
    erros = ErroDetalheSerializer(
        many=True, help_text="Erros detalhados; pode ser vazio."
    )
