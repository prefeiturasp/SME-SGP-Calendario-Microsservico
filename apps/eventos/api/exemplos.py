"""Parâmetros e exemplos da documentação dos endpoints de eventos."""

from drf_spectacular.utils import OpenApiExample, OpenApiParameter

HEADERS_USUARIO = [
    OpenApiParameter(
        name="X-Usuario-Rf",
        type=str,
        location=OpenApiParameter.HEADER,
        required=True,
        description="RF do usuário que executa a ação.",
        examples=[OpenApiExample("RF", value="0000001")],
    ),
    OpenApiParameter(
        name="X-Usuario-Nome",
        type=str,
        location=OpenApiParameter.HEADER,
        required=False,
        description="Nome do usuário que executa a ação.",
        examples=[OpenApiExample("Nome", value="Fulano de Tal")],
    ),
]

_EVENTO_SIMPLES = {
    "tipo_calendario_id": 1,
    "tipo_evento_id": 20,
    "nome": "Evento de teste",
    "descricao": "Descrição do evento",
    "data_inicio": "2026-03-10",
    "data_fim": None,
    "dre_id": None,
    "ue_id": None,
    "bimestre": [],
    "data_confirmada": False,
}

EXEMPLOS_CADASTRO = [
    OpenApiExample(
        "Cadastro simples",
        value=_EVENTO_SIMPLES,
        request_only=True,
    ),
    OpenApiExample(
        "Evento de uma UE",
        value={**_EVENTO_SIMPLES, "dre_id": "100000", "ue_id": "900001"},
        request_only=True,
    ),
    OpenApiExample(
        "Repetido toda terça-feira",
        value={
            **_EVENTO_SIMPLES,
            "recorrencia_eventos": {
                "data_inicio": "2026-03-10",
                "data_fim": "2026-04-28",
                "padrao": 1,
                "dias_da_semana": [2],
                "repete_a_cada": 1,
            },
        },
        request_only=True,
    ),
    OpenApiExample(
        "Repetido todo dia 15",
        value={
            **_EVENTO_SIMPLES,
            "recorrencia_eventos": {
                "data_inicio": "2026-03-10",
                "data_fim": "2026-06-30",
                "padrao": 2,
                "padrao_recorrencia_mensal": 0,
                "dia_de_ocorrencia": 15,
                "repete_a_cada": 1,
            },
        },
        request_only=True,
    ),
    OpenApiExample(
        "Copiado para outro calendário",
        value={
            **_EVENTO_SIMPLES,
            "tipos_calendario_para_copiar": [
                {"tipo_calendario_id": 2, "nome_calendario": "Calendário 2"}
            ],
        },
        request_only=True,
    ),
    OpenApiExample(
        "Confirmando a data (após o 602)",
        value={**_EVENTO_SIMPLES, "data_confirmada": True},
        request_only=True,
    ),
]

EXEMPLOS_ALTERACAO = [
    OpenApiExample(
        "Alteração simples",
        value=_EVENTO_SIMPLES,
        request_only=True,
    ),
    OpenApiExample(
        "Alteração repassada à série",
        value={**_EVENTO_SIMPLES, "alterar_a_recorrencia_completa": True},
        request_only=True,
    ),
]

EXEMPLOS_EXCLUSAO = [
    OpenApiExample(
        "Exclusão em lote",
        value={"ids": [1, 2]},
        request_only=True,
    ),
]
