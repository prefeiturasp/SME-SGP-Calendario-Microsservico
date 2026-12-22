"""Exemplos de respostas para a documentação da API do app eventos."""

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiTypes,
)

from apps.core.api.excecoes import montar_corpo_erro
from apps.core.constants import Mes
from apps.eventos.constants import DIA_MAXIMO_DO_MES
from apps.eventos.erros import (
    CODIGO_PAGINACAO_INVALIDA,
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
    MENSAGEM_CAMPO_OBRIGATORIO,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
)

_PARAMETRO_CODIGO_UUID = OpenApiParameter(
    name="codigo_uuid",
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
    description="Código UUID do tipo de evento.",
)

_PARAMETRO_MES = OpenApiParameter(
    name="mes",
    type={"type": "integer", "enum": [mes.value for mes in Mes]},
    location=OpenApiParameter.PATH,
    description="Mês.",
)

_PARAMETRO_DIA = OpenApiParameter(
    name="dia",
    type={"type": "integer", "minimum": 1, "maximum": DIA_MAXIMO_DO_MES},
    location=OpenApiParameter.PATH,
    description="Dia do mês.",
)

_EXEMPLO_CADASTRO_INVALIDO = OpenApiExample(
    "Dados inválidos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_INVALIDO,
        [
            "O campo Descrição do evento é obrigatório",
        ],
    ),
    response_only=True,
)

_EXEMPLO_DESCRICAO_OBRIGATORIA = OpenApiExample(
    "Descrição obrigatória",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
        MENSAGEM_CAMPO_OBRIGATORIO.format(campo="Descrição"),
    ),
    response_only=True,
)

_EXEMPLO_JA_EXISTE = OpenApiExample(
    "Tipo de evento já existe",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
        MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    ),
    response_only=True,
)

_CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"

_EXEMPLO_ITEM = {
    "id": 1,
    "codigo_uuid": _CODIGO_TIPO,
    "descricao": "Provão São Paulo",
    "letivo": 1,
    "local_ocorrencia": 1,
    "tipo_data": 1,
    "concomitancia": True,
    "dependencia": False,
    "ativo": True,
}

_EXEMPLO_DETALHE = OpenApiExample(
    "Tipo de evento",
    value={
        **_EXEMPLO_ITEM,
        "possui_eventos": True,
        "criado_em": "2026-01-05T08:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
    },
    response_only=True,
)

_EXEMPLO_NAO_ENCONTRADO = OpenApiExample(
    "Tipo de evento não encontrado",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_NAO_ENCONTRADO, MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO
    ),
    response_only=True,
)

_EXEMPLO_LISTAGEM = OpenApiExample(
    "Página de tipos de evento",
    value={
        "itens": [_EXEMPLO_ITEM],
        "total_itens": 1,
        "pagina_atual": 1,
        "tamanho_pagina": 1,
    },
    response_only=True,
)

_EXEMPLO_PAGINACAO_INVALIDA = OpenApiExample(
    "Paginação inválida",
    value=montar_corpo_erro(
        CODIGO_PAGINACAO_INVALIDA,
        "pagina_atual: Certifque-se de que este valor seja maior ou "
        "igual a 1.",
    ),
    response_only=True,
)

_EXEMPLO_ALTERADO = OpenApiExample(
    "Tipo de evento alterado",
    value={
        **_EXEMPLO_ITEM,
        "descricao": "Provão São Paulo 2026",
        "ativo": True,
        "possui_eventos": False,
        "criado_em": "2026-01-05T08:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": "2026-11-23T10:00:00-03:00",
        "alterado_por": "Sistema",
        "alterado_rf": "0",
    },
    response_only=True,
)

_EXEMPLO_POSSUI_EVENTOS = OpenApiExample(
    "Tipo de evento possui eventos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
        MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    ),
    response_only=True,
)

_EXEMPLO_PARAMETROS_INVALIDOS = OpenApiExample(
    "Códigos UUID inválidos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
        ["Os códigos UUID dos tipos de evento são inválidos."],
    ),
    response_only=True,
)
