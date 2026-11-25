"""Códigos e mensagens de erro do cadastro de eventos."""

from enum import StrEnum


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
        "Tipo de evento não encontrado."
    ),
    CodigoErroEvento.CONFIRMACAO_NECESSARIA: (
        "Confirme a data para manter o evento."
    ),
    CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO: (
        "Não é possível alterar um evento em aprovação ou somente leitura."
    ),
    CodigoErroEvento.RECORRENCIA_INVALIDA: (
        "A recorrência informada é inválida."
    ),
    CodigoErroEvento.RECORRENCIA_EXCEDE_LIMITE: (
        "A recorrência gera mais eventos do que o permitido."
    ),
}
