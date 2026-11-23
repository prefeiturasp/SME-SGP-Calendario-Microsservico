"""Códigos de domínio do calendário (tipos, modalidades, status)."""

from apps.core.constants import ModalidadeTipoCalendario, Periodo

PAGINACAO_INVALIDA = "PAGINACAO_INVALIDA"

TIPO_CALENDARIO_NAO_ENCONTRADO = "TIPO_CALENDARIO_NAO_ENCONTRADO"
MENSAGEM_TIPO_CALENDARIO_NAO_ENCONTRADO = "Tipo de calendário não encontrado."

TIPO_CALENDARIO_INVALIDO = "TIPO_CALENDARIO_INVALIDO"

SEMESTRE_OBRIGATORIO = "SEMESTRE_OBRIGATORIO"
MENSAGEM_SEMESTRE_OBRIGATORIO = (
    "Semestre é obrigatório quando o calendário escolar é do tipo EJA ou CELP."
)

SEMESTRE_NAO_PERMITIDO = "SEMESTRE_NAO_PERMITIDO"
MENSAGEM_SEMESTRE_NAO_PERMITIDO = (
    "Semestre não pode ser informado quando o calendário escolar não é do "
    "tipo EJA ou CELP."
)

TIPO_CALENDARIO_JA_EXISTE = "TIPO_CALENDARIO_JA_EXISTE"
MENSAGEM_TIPO_CALENDARIO_JA_EXISTE = (
    "O Tipo de Calendário Escolar '{nome}' já existe"
)

TIPO_CALENDARIO_POSSUI_EVENTOS = "TIPO_CALENDARIO_POSSUI_EVENTOS"
MENSAGEM_TIPO_CALENDARIO_POSSUI_EVENTOS = (
    "Houve um erro ao excluir o tipo de calendário '{nome}'. O tipo de "
    "calendário possui eventos vinculados. Exclua primeiro os eventos para "
    "depois remover o tipo de calendário escolar"
)

TAMANHO_MAXIMO_NOME = 50

PERIODOS_CHOICES = (
    (Periodo.ANUAL.value, "Anual"),
    (Periodo.SEMESTRAL.value, "Semestral"),
)
DESCRICAO_PERIODO: dict[int, str] = dict(PERIODOS_CHOICES)

MODALIDADES_CHOICES = (
    (ModalidadeTipoCalendario.FUNDAMENTAL_MEDIO.value, "Fundamental/Médio"),
    (ModalidadeTipoCalendario.EJA.value, "EJA"),
    (ModalidadeTipoCalendario.INFANTIL.value, "Infantil"),
    (ModalidadeTipoCalendario.CELP.value, "CELP"),
)

NUMERO_PAGINA_PADRAO = 1
NUMERO_REGISTROS_PADRAO = 10
NUMERO_REGISTROS_MAXIMO = 100
