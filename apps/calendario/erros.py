"""Códigos e mensagens de erro do domínio de calendário."""

from typing import Final

CODIGO_CAMPO_OBRIGATORIO: Final = "TIPO_CALENDARIO_CAMPO_OBRIGATORIO"
CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: Final = (
    "TIPO_CALENDARIO_EXCLUSAO_BLOQUEADA_POR_EVENTOS"
)
CODIGO_MODALIDADE_INVALIDA: Final = "TIPO_CALENDARIO_MODALIDADE_INVALIDA"
CODIGO_NAO_ENCONTRADO: Final = "TIPO_CALENDARIO_NAO_ENCONTRADO"
CODIGO_NOME_DUPLICADO: Final = "TIPO_CALENDARIO_NOME_DUPLICADO"
CODIGO_NOME_INVALIDO: Final = "TIPO_CALENDARIO_NOME_INVALIDO"
CODIGO_PERIODO_INVALIDO: Final = "TIPO_CALENDARIO_PERIODO_INVALIDO"
CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS: Final = (
    "TIPO_CALENDARIO_PARAMETROS_EXCLUSAO_INVALIDOS"
)
CODIGO_SEMESTRE_NAO_PERMITIDO: Final = "TIPO_CALENDARIO_SEMESTRE_NAO_PERMITIDO"
CODIGO_SEMESTRE_OBRIGATORIO: Final = "TIPO_CALENDARIO_SEMESTRE_OBRIGATORIO"
CODIGO_SITUACAO_INVALIDA: Final = "TIPO_CALENDARIO_SITUACAO_INVALIDA"
CODIGO_UUID_INVALIDO: Final = "TIPO_CALENDARIO_UUID_INVALIDO"

MENSAGEM_CAMPO_OBRIGATORIO: Final = "O campo {campo} é obrigatório."
MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS: Final = (
    "Não é permitido excluir um tipo de calendário que possui eventos."
)
MENSAGEM_MODALIDADE_UUID_INVALIDA: Final = (
    "A modalidade deve ser informada por um UUID válido."
)
MENSAGEM_MODALIDADE_NAO_ENCONTRADA: Final = (
    "A modalidade informada não existe."
)
MENSAGEM_NAO_ENCONTRADO: Final = (
    "O tipo de calendário informado não foi encontrado."
)
MENSAGEM_NOME_DUPLICADO: Final = (
    "Já existe um tipo de calendário com esse nome."
)
MENSAGEM_NOME_NAO_TEXTUAL: Final = "O nome deve ser um texto."
MENSAGEM_NOME_TAMANHO_INVALIDO: Final = (
    "O nome deve ter entre 1 e 50 caracteres."
)
MENSAGEM_PERIODO_INVALIDO: Final = (
    "O período deve ser 1 - Anual ou 2 - Semestral."
)
MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS: Final = (
    "Deve ser informada uma lista de códigos UUID válidos."
)
MENSAGEM_SEMESTRE_NAO_PERMITIDO: Final = (
    "O semestre não é permitido para a modalidade informada."
)
MENSAGEM_SEMESTRE_OBRIGATORIO: Final = (
    "O semestre é obrigatório para a modalidade informada."
)
MENSAGEM_SITUACAO_INVALIDA: Final = "A situação deve ser Ativo ou Inativo."
MENSAGEM_UUID_INVALIDO: Final = "O código UUID informado é inválido."

PERIODOS_JA_CADASTRADOS: Final = "PERIODOS_ESCOLARES_JA_CADASTRADOS"
PERIODOS_NAO_CADASTRADOS: Final = "PERIODOS_ESCOLARES_NAO_CADASTRADOS"
BIMESTRES_INVALIDOS: Final = "BIMESTRES_INVALIDOS"
MENSAGEM_SOBREPOSICAO_BIMESTRES: Final = (
    "O início do {n}º bimestre deve ser posterior ao fim do {m}º bimestre."
)
