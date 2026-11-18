"""Códigos de domínio compartilhados entre os apps do calendário."""

from enum import IntEnum


class Periodo(IntEnum):
    """Duração do tipo de calendário."""

    ANUAL = 1
    SEMESTRAL = 2


class EventoLetivo(IntEnum):
    """Valores de ``letivo`` do evento e do tipo de evento."""

    SIM = 1
    NAO = 2
    OPCIONAL = 3

    @classmethod
    def get_letivo(cls, value: int) -> "EventoLetivo | None":
        """Retorna o evento letivo."""
        try:
            return cls(value)
        except ValueError:
            return None


LETIVO_INFORMATIVOS = frozenset({0, 4})


class StatusEvento(IntEnum):
    """Situação de aprovação do evento."""

    APROVADO = 1
    AGUARDANDO_APROVACAO = 2
    RECUSADO = 3


class LocalOcorrencia(IntEnum):
    """Onde um tipo de evento pode ser cadastrado."""

    UE = 1
    DRE = 2
    SME = 3
    SME_UE = 4
    TODOS = 5


class CodigoTipoEvento(IntEnum):
    """Códigos de ``evento_tipo.codigo`` usados pelas regras."""

    SEM_ATRIBUICAO = 0
    CONSELHO_DE_CLASSE = 1
    EVENTO_DRE = 2
    FECHAMENTO_BIMESTRE = 3
    FERIADO = 4
    FERIAS_DOCENTES = 5
    LIBERACAO_EXCEPCIONAL = 6
    LIBERACAO_BOLETIM = 7
    ORGANIZACAO_ESCOLAR = 8
    OUTROS = 9
    PROJETO_POLITICO_PEDAGOGICO = 10
    RECESSO = 11
    RECREIO_NAS_FERIAS = 12
    REPOSICAO_DE_AULA = 13
    REPOSICAO_DO_DIA = 14
    REPOSICAO_NO_RECESSO = 15
    REUNIAO_PEDAGOGICA = 16
    REUNIAO_APM = 17
    REUNIAO_CONSELHO_ESCOLAR = 18
    REUNIAO_RESPONSAVEIS = 19
    SONDAGEM = 20
    SUSPENSAO_ATIVIDADES = 21
    FORMACAO = 22
    CURSO = 23
    ENCONTRO_MENSAL = 24
    SEMINARIO = 25
    PALESTRA = 26
    REUNIAO = 27
    ITINERANCIA_PAAI = 28


class TipoData(IntEnum):
    """Valores de ``tipo_data`` tipo de evento."""

    UNICO = 1
    INICIO_FIM = 2
