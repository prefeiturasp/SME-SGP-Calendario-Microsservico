"""Códigos de domínio do calendário (tipos, modalidades, status)."""

from apps.core.constants import Periodo

PAGINACAO_INVALIDA = "PAGINACAO_INVALIDA"

TIPO_CALENDARIO_INVALIDO = "TIPO_CALENDARIO_INVALIDO"

TAMANHO_MAXIMO_NOME = 50

PERIODOS_CHOICES = (
    (Periodo.ANUAL.value, "Anual"),
    (Periodo.SEMESTRAL.value, "Semestral"),
)
DESCRICAO_PERIODO: dict[int, str] = dict(PERIODOS_CHOICES)

NUMERO_PAGINA_PADRAO = 1
NUMERO_REGISTROS_PADRAO = 10
NUMERO_REGISTROS_MAXIMO = 100
