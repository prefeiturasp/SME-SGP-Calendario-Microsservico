"""Códigos de domínio dos eventos do Calendário Escolar."""

from enum import IntEnum

TAMANHO_PAGINA_PADRAO = 10
TAMANHO_PAGINA_MAXIMO = 100
TAMANHO_MAXIMO_NOME = 200
TAMANHO_MAXIMO_DESCRICAO = 500
LIMITE_OCORRENCIAS_RECORRENCIA = 400
DIA_MAXIMO_DO_MES = 31


class PadraoRecorrencia(IntEnum):
    """Forma como um evento se repete."""

    SEMANAL = 1
    MENSAL = 2


class PadraoRecorrenciaMensal(IntEnum):
    """Dia do mês em que um evento mensal se repete."""

    NO_DIA = 0
    PRIMEIRA = 1
    SEGUNDA = 2
    TERCEIRA = 3
    QUARTA = 4
    ULTIMA = 5


MENSAGEM_EVENTO_CADASTRADO = "Evento cadastrado com sucesso."
MENSAGEM_EVENTO_ALTERADO = "Evento alterado com sucesso."
MENSAGEM_EVENTOS_EXCLUIDOS = "Eventos excluídos com sucesso."
