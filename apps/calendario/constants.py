"""Códigos de domínio do calendário (tipos, modalidades, status)."""

from apps.core.constants import ModalidadeTipoCalendario, Periodo

PAGINACAO_INVALIDA = "PAGINACAO_INVALIDA"

TIPO_CALENDARIO_NAO_ENCONTRADO = "TIPO_CALENDARIO_NAO_ENCONTRADO"
MENSAGEM_TIPO_CALENDARIO_NAO_ENCONTRADO = "Tipo de calendário não encontrado."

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
