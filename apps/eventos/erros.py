"""Códigos e mensagens de erro do domínio de eventos."""

from typing import Final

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
CODIGO_TIPO_EVENTO_NAO_ENCONTRADO: Final = "TIPO_EVENTO_NAO_ENCONTRADO"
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
MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO: Final = (
    "O tipo de evento informado não existe."
)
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
