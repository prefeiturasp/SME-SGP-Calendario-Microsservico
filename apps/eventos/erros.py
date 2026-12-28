"""Códigos e mensagens de erro do cadastro de eventos."""

from enum import StrEnum
from typing import Final


class CodigoErroEvento(StrEnum):
    """Códigos de erro do cadastro de eventos."""

    VALIDACAO = "VALIDACAO"
    CAMPO_OBRIGATORIO = "CAMPO_OBRIGATORIO"
    CAMPO_EXCEDE_TAMANHO = "CAMPO_EXCEDE_TAMANHO"
    DESCRICAO_OBRIGATORIA = "DESCRICAO_OBRIGATORIA"
    FERIADO_OBRIGATORIO = "FERIADO_OBRIGATORIO"
    BIMESTRE_OBRIGATORIO = "BIMESTRE_OBRIGATORIO"
    DATA_FIM_OBRIGATORIA = "DATA_FIM_OBRIGATORIA"
    ESCOPO_INVALIDO = "ESCOPO_INVALIDO"
    LOCAL_OCORRENCIA_INVALIDO = "LOCAL_OCORRENCIA_INVALIDO"
    EVENTO_NAO_ENCONTRADO = "EVENTO_NAO_ENCONTRADO"
    TIPO_EVENTO_NAO_ENCONTRADO = "TIPO_EVENTO_NAO_ENCONTRADO"
    CONFIRMACAO_NECESSARIA = "CONFIRMACAO_NECESSARIA"
    EVENTO_NAO_PODE_SER_ALTERADO = "EVENTO_NAO_PODE_SER_ALTERADO"
    RECORRENCIA_INVALIDA = "RECORRENCIA_INVALIDA"
    RECORRENCIA_EXCEDE_LIMITE = "RECORRENCIA_EXCEDE_LIMITE"
    CALENDARIO_NAO_ENCONTRADO = "CALENDARIO_NAO_ENCONTRADO"
    FERIADO_NAO_ENCONTRADO = "FERIADO_NAO_ENCONTRADO"
    FERIADO_NAO_PODE_SER_EXCLUIDO = "FERIADO_NAO_PODE_SER_EXCLUIDO"
    FERIADO_MANUAL_INVALIDO = "FERIADO_MANUAL_INVALIDO"
    FERIADO_JA_CADASTRADO = "FERIADO_JA_CADASTRADO"
    UE_FORA_DA_DRE = "UE_FORA_DA_DRE"
    DATA_INVALIDA = "DATA_INVALIDA"


MENSAGENS_ERRO_EVENTO = {
    CodigoErroEvento.VALIDACAO: "O evento não pôde ser salvo.",
    CodigoErroEvento.CAMPO_OBRIGATORIO: "Campo obrigatório.",
    CodigoErroEvento.CAMPO_EXCEDE_TAMANHO: (
        "O texto excede o tamanho máximo permitido."
    ),
    CodigoErroEvento.DESCRICAO_OBRIGATORIA: (
        "A descrição é obrigatória para este tipo de evento."
    ),
    CodigoErroEvento.FERIADO_OBRIGATORIO: (
        "Informe o feriado para o evento do tipo Feriado."
    ),
    CodigoErroEvento.BIMESTRE_OBRIGATORIO: (
        "Informe ao menos um bimestre para este tipo de evento."
    ),
    CodigoErroEvento.DATA_FIM_OBRIGATORIA: (
        "A data de fim é obrigatória para este tipo de evento."
    ),
    CodigoErroEvento.ESCOPO_INVALIDO: (
        "Informe a DRE para cadastrar um evento de UE."
    ),
    CodigoErroEvento.LOCAL_OCORRENCIA_INVALIDO: (
        "Este tipo de evento não pode ser cadastrado neste nível."
    ),
    CodigoErroEvento.EVENTO_NAO_ENCONTRADO: "Evento não encontrado.",
    CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO: (
        "O tipo de evento informado não existe."
    ),
    CodigoErroEvento.CONFIRMACAO_NECESSARIA: (
        "Confirme a data para manter o evento."
    ),
    CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO: (
        "Não é possível alterar um evento em aprovação, somente leitura ou "
        "gerado pelo sistema."
    ),
    CodigoErroEvento.RECORRENCIA_INVALIDA: (
        "A recorrência informada é inválida."
    ),
    CodigoErroEvento.RECORRENCIA_EXCEDE_LIMITE: (
        "A recorrência gera mais eventos do que o permitido."
    ),
    CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO: (
        "O tipo de calendário informado não existe."
    ),
    CodigoErroEvento.FERIADO_NAO_ENCONTRADO: (
        "O feriado informado não existe."
    ),
    CodigoErroEvento.FERIADO_NAO_PODE_SER_EXCLUIDO: (
        "Não é possível excluir um evento de feriado. "
        "Nenhum evento foi excluído."
    ),
    CodigoErroEvento.FERIADO_MANUAL_INVALIDO: (
        "Selecione um feriado móvel ativo do ano letivo e informe uma data "
        "desse ano, no nível SME e como dia não letivo."
    ),
    CodigoErroEvento.FERIADO_JA_CADASTRADO: (
        "Este feriado já está cadastrado no calendário."
    ),
    CodigoErroEvento.UE_FORA_DA_DRE: "A UE informada não pertence à DRE.",
    CodigoErroEvento.DATA_INVALIDA: "Data inválida para o calendário.",
}

CODIGO_PAGINACAO_INVALIDA = "PAGINACAO_INVALIDA"
CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS = "TIPO_EVENTO_PARAMETROS_INVALIDOS"
CODIGO_TIPO_EVENTO_INVALIDO = "TIPO_EVENTO_INVALIDO"
CODIGO_TIPO_EVENTO_PAGINA_INVALIDA: Final = "TIPO_EVENTO_PAGINA_INVALIDA"
CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA: Final = (
    "TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA"
)
CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO: Final = "TIPO_EVENTO_CAMPO_OBRIGATORIO"
CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: Final = (
    "TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS"
)
CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO: Final = (
    "CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO"
)
CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA: Final = (
    "CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA"
)
CODIGO_TIPO_EVENTO_NAO_ENCONTRADO: Final = (
    CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO.value
)
CODIGO_TIPO_EVENTO_LETIVO_INVALIDO: Final = "TIPO_EVENTO_LETIVO_INVALIDO"
CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO: Final = (
    "TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO"
)
CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO: Final = "TIPO_EVENTO_TIPO_DATA_INVALIDO"
CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA: Final = (
    "TIPO_EVENTO_DESCRICAO_DUPLICADA"
)

MENSAGEM_CAMPO_OBRIGATORIO: Final = "O campo {campo} é obrigatório."
MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: Final = (
    "Não é permitido excluir um tipo de evento que pertence a um evento."
)
MENSAGEM_TIPO_EVENTO_CODIGO_UUID_INVALIDO: Final = (
    "O código do tipo de evento deve ser informado por um UUID válido."
)
MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO: Final = MENSAGENS_ERRO_EVENTO[
    CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO
]
MENSAGEM_TIPO_EVENTO_DESCRICAO_NAO_TEXTUAL: Final = (
    "A descrição deve ser um texto."
)
MENSAGEM_TIPO_EVENTO_DESCRICAO_TAMANHO_INVALIDO: Final = (
    "A descrição deve ter entre 1 e {tamanho_maximo} caracteres."
)
MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO: Final = (
    "O campo letivo deve ser 1 - Sim, 2 - Não ou 3 - Opcional."
)
MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO: Final = (
    "O campo local de ocorrência deve ser 1 - UE, 2 - DRE, 3 - SME, "
    "4 - SME_UE ou 5 - TODOS."
)
MENSAGEM_TIPO_EVENTO_TIPO_DATA_INVALIDO: Final = (
    "O campo tipo de data deve ser 1 - UNICO, 2 - INICIO_FIM."
)
MENSAGEM_TIPO_EVENTO_PAGINA_INVALIDA: Final = (
    "O parâmetro página atual deve ser um número inteiro não negativo."
)
MENSAGEM_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA: Final = (
    "O parâmetro tamanho da página deve ser um número inteiro positivo."
)
MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA: Final = (
    "Já existe um tipo de evento com essa descrição."
)
