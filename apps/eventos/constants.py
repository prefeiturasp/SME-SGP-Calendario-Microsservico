"""Códigos de domínio dos eventos do Calendário Escolar."""

from apps.core.constants import EventoLetivo, LocalOcorrencia, TipoData

TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO = 200
TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE = 100

TIPO_EVENTO_LETIVO = (
    (EventoLetivo.SIM.value, "Sim"),
    (EventoLetivo.NAO.value, "Não"),
    (EventoLetivo.OPCIONAL.value, "Opcional"),
)

TIPO_EVENTO_LOCAL_OCORRENCIA_CHOICES = [
    (e.value, e.name) for e in LocalOcorrencia
]

TIPO_EVENTO_TIPO_DATA = (
    (TipoData.UNICO.value, "Único"),
    (TipoData.INICIO_FIM.value, "Início e Fim"),
)
