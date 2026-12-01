"""Parâmetros e exemplos da documentação dos endpoints de eventos."""

from drf_spectacular.utils import OpenApiExample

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
        value={
            "codigos_uuid": [
                "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                "9b2e7c1d-4a5f-4e8b-a1c3-6d7f8e9a0b1c",
            ]
        },
        request_only=True,
    ),
]
