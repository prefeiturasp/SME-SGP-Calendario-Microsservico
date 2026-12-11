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
CODIGO_PERIODO_INCOMPATIVEL_MODALIDADE: Final = (
    "TIPO_CALENDARIO_PERIODO_INCOMPATIVEL_MODALIDADE"
)
CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS: Final = (
    "TIPO_CALENDARIO_PARAMETROS_EXCLUSAO_INVALIDOS"
)
CODIGO_SEMESTRE_NAO_PERMITIDO: Final = "TIPO_CALENDARIO_SEMESTRE_NAO_PERMITIDO"
CODIGO_SEMESTRE_OBRIGATORIO: Final = "TIPO_CALENDARIO_SEMESTRE_OBRIGATORIO"
CODIGO_SITUACAO_INVALIDA: Final = "TIPO_CALENDARIO_SITUACAO_INVALIDA"
CODIGO_UUID_INVALIDO: Final = "TIPO_CALENDARIO_UUID_INVALIDO"
CODIGO_TIPO_EVENTO_FERIADO_NAO_ENCONTRADO: Final = (
    "TIPO_EVENTO_FERIADO_NAO_ENCONTRADO"
)
CODIGO_TIPO_EVENTO_FERIADO_INVALIDO: Final = "TIPO_EVENTO_FERIADO_INVALIDO"
MENSAGEM_TIPO_EVENTO_FERIADO_INVALIDO: Final = (
    "O tipo de evento Feriado deve estar configurado no nível SME e como "
    "não letivo."
)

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
MENSAGEM_PERIODO_INCOMPATIVEL_MODALIDADE: Final = (
    "O período informado não é permitido para a modalidade."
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
MENSAGEM_TIPO_EVENTO_FERIADO_NAO_ENCONTRADO: Final = (
    "Nenhum tipo de evento de feriado ativo foi encontrado."
)

PERIODOS_JA_CADASTRADOS: Final = "PERIODOS_ESCOLARES_JA_CADASTRADOS"
PERIODOS_NAO_CADASTRADOS: Final = "PERIODOS_ESCOLARES_NAO_CADASTRADOS"
BIMESTRES_INVALIDOS: Final = "BIMESTRES_INVALIDOS"
MENSAGEM_SOBREPOSICAO_BIMESTRES: Final = (
    "O início do {n}º bimestre deve ser posterior ao fim do {m}º bimestre."
)
CODIGO_FERIADO_ABRANGENCIA_INVALIDA: Final = (
    "TIPO_FERIADO_ABRANGENCIA_INVALIDA"
)
CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS: Final = (
    "TIPO_FERIADO_BLOQUEADO_POR_EVENTOS"
)
CODIGO_FERIADO_DATA_INVALIDA: Final = "TIPO_FERIADO_DATA_INVALIDA"
CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA: Final = (
    "TIPO_FERIADO_EXCLUSAO_NAO_PERMITIDA"
)
CODIGO_FERIADO_NAO_ENCONTRADO: Final = "TIPO_FERIADO_NAO_ENCONTRADO"
CODIGO_FERIADO_NOME_DUPLICADO: Final = "TIPO_FERIADO_NOME_DUPLICADO"
CODIGO_FERIADO_NOME_INVALIDO: Final = "TIPO_FERIADO_NOME_INVALIDO"
CODIGO_FERIADO_SELECAO_VAZIA: Final = "TIPO_FERIADO_SELECAO_VAZIA"
CODIGO_FERIADO_SITUACAO_INVALIDA: Final = "TIPO_FERIADO_SITUACAO_INVALIDA"
CODIGO_FERIADO_TIPO_INVALIDO: Final = "TIPO_FERIADO_TIPO_INVALIDO"
CODIGO_FERIADO_UUID_INVALIDO: Final = "TIPO_FERIADO_UUID_INVALIDO"

MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA: Final = (
    "Informe a abrangência: Nacional, Estadual ou Municipal."
)
MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS: Final = (
    "O feriado '{nome}' possui eventos vinculados e não pode ser alterado "
    "nem excluído."
)
MENSAGEM_FERIADO_DATA_29_FEVEREIRO: Final = (
    "Feriado fixo não pode ser em 29/02, que não existe todo ano."
)
MENSAGEM_FERIADO_DATA_FORMATO: Final = (
    "Informe a data do feriado no formato AAAA-MM-DD."
)
MENSAGEM_FERIADO_DATA_OBRIGATORIA: Final = "Informe a data do feriado."
MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA: Final = (
    "Nenhum tipo de feriado foi excluído."
)
MENSAGEM_FERIADO_NAO_ENCONTRADO: Final = (
    "O tipo de feriado informado não foi encontrado."
)
MENSAGEM_FERIADO_NOME_DUPLICADO: Final = "O feriado '{nome}' já existe."
MENSAGEM_FERIADO_NOME_OBRIGATORIO: Final = "Informe o nome do feriado."
MENSAGEM_FERIADO_NOME_TAMANHO: Final = (
    "O nome deve ter no máximo 50 caracteres."
)
MENSAGEM_FERIADO_SELECAO_VAZIA: Final = "Informe ao menos um tipo de feriado."
MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO: Final = (
    "Um ou mais tipos de feriado selecionados não existem mais."
)
MENSAGEM_FERIADO_SITUACAO_INVALIDA: Final = (
    "Informe a situação: ativo ou inativo."
)
MENSAGEM_FERIADO_TIPO_INVALIDO: Final = "Informe o tipo: Fixo ou Móvel."
MENSAGEM_FERIADO_UUID_INVALIDO: Final = (
    "O código UUID do tipo de feriado é inválido."
)
