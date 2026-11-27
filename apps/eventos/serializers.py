"""Serializers do app eventos: validam entrada e formatam saída."""

from typing import Any

from rest_framework import serializers

from apps.core.serializers import (
    FiltroPaginacaoSerializer,
    RespostaPaginadaSerializer,
)
from apps.eventos.constants import (
    TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
    TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO,
    TIPO_EVENTO_LETIVO,
    TIPO_EVENTO_LOCAL_OCORRENCIA_CHOICES,
    TIPO_EVENTO_TIPO_DATA,
)
from apps.eventos.models import EventoTipo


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


class TipoEventoItemListaSerializer(serializers.ModelSerializer):
    """Campos de um tipo de evento na listagem."""

    possui_eventos = serializers.BooleanField(
        help_text="Indica se o tipo de evento está associado a evento(s).",
    )

    class Meta:
        """Metadados do serializer."""

        model = EventoTipo
        fields = [
            "id",
            "alterado_em",
            "alterado_por",
            "alterado_rf",
            "ativo",
            "concomitancia",
            "criado_em",
            "criado_por",
            "criado_rf",
            "dependencia",
            "possui_eventos",
            "descricao",
            "letivo",
            "local_ocorrencia",
            "tipo_data",
            "somente_leitura",
            "codigo_uuid",
        ]


class TipoEventoFiltroSerializer(FiltroPaginacaoSerializer):
    """Formato do filtro de listagem de tipos de evento."""

    descricao = serializers.CharField(
        required=False,
        help_text="Descrição parcial do tipo de evento.",
    )
    letivo = serializers.IntegerField(
        required=False,
        help_text="Letivo do tipo de evento.",
    )
    local_ocorrencia = serializers.IntegerField(
        required=False,
        help_text="Local de ocorrência do tipo de evento.",
    )


class TipoEventoListaSerializer(RespostaPaginadaSerializer):
    """Formato da resposta de listagem de tipos de evento."""

    itens = TipoEventoItemListaSerializer(many=True)  # type: ignore[assignment]


class TipoEventoCadastroSerializer(serializers.Serializer):
    """Formato de criação de um tipo de evento."""

    descricao = serializers.CharField(
        max_length=TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO,
        error_messages=_mensagens_erro(
            "O campo Descrição do Tipo de Evento é obrigatório",
            max_length=(
                "O Descrição do Tipo de Evento deve conter no "
                f"máximo {TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO} caracteres."
            ),
        ),
        help_text=(
            "Descrição do tipo de evento, com até "
            f"{TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO} caracteres."
        ),
    )
    local_ocorrencia = serializers.ChoiceField(
        choices=TIPO_EVENTO_LOCAL_OCORRENCIA_CHOICES,
        error_messages=_mensagens_erro(
            "O Local de Ocorrência é obrigatório.",
            invalid_choice="O Local de Ocorrência informado é inválido.",
        ),
        help_text="Código do local de ocorrência do tipo de evento.",
    )
    letivo = serializers.ChoiceField(
        choices=TIPO_EVENTO_LETIVO,
        error_messages=_mensagens_erro(
            "O Letivo é obrigatório.",
            invalid_choice="O Letivo informado é inválido.",
        ),
        help_text="Código do letivo do tipo de evento.",
    )
    concomitancia = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Concomitância é obrigatório",
            invalid="O campo Concomitância deve ser verdadeiro ou falso.",
        ),
        help_text="Indica se o tipo de evento pode ocorrer ao mesmo "
        "tempo que outros eventos no calendário.",
    )
    tipo_data = serializers.ChoiceField(
        choices=TIPO_EVENTO_TIPO_DATA,
        error_messages=_mensagens_erro(
            "O Tipo de Data é obrigatório.",
            invalid_choice="O Tipo de Data informado é inválido.",
        ),
        help_text="Código do tipo de data do tipo de evento.",
    )
    dependencia = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Concomitância é obrigatório",
            invalid="O campo Concomitância deve ser verdadeiro ou falso.",
        ),
        help_text="Campo de dependência do tipo de evento.",
    )
    ativo = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Ativo é obrigatório",
            invalid="O campo Ativo deve ser verdadeiro ou falso.",
        ),
        help_text="Indica se o tipo de evento está ativo.",
    )


class TipoEventoExcluirSerializer(serializers.Serializer):
    """Formato de exclusão de tipos de evento."""

    codigos_uuid = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
        max_length=TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
        help_text=(
            "Lista de códigos UUID dos tipos de evento a serem excluídos "
            f"(máximo de {TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE})."
        ),
        required=True,
    )
