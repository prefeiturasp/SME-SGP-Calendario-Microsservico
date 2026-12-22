"""Códigos de domínio compartilhados entre os apps do calendário."""

from enum import IntEnum
from uuid import UUID

PAGINA_PADRAO_PAGINACAO = 1
QUANTIDADE_REGISTROS_PADRAO = 10
QUANTIDADE_REGISTROS_MAXIMO = 100


class Periodo(IntEnum):
    """Duração do tipo de calendário."""

    ANUAL = 1
    SEMESTRAL = 2


class ModalidadeTipoCalendario(IntEnum):
    """Modalidade de ensino do tipo de calendário."""

    FUNDAMENTAL_MEDIO = 1
    EJA = 2
    INFANTIL = 3
    CELP = 4


class Aplicacao(IntEnum):
    """Aplicação de origem do período de fechamento, como no legado."""

    SGP = 1
    SONDAGEM_APLICACAO = 2
    SONDAGEM_DIGITACAO = 3


class ModalidadePedagogica(IntEnum):
    """Modalidade pedagógica usada pelas turmas."""

    EDUCACAO_INFANTIL = 1
    EDUCACAO_DE_JOVENS_E_ADULTOS = 3
    CIEJA = 4
    ENSINO_FUNDAMENTAL = 5
    ENSINO_MEDIO = 6
    CMCT = 7
    MOVA = 8
    ETEC = 9
    CELP = 10


class EventoLetivo(IntEnum):
    """Valores de ``letivo`` do evento e do tipo de evento."""

    SIM = 1
    NAO = 2
    OPCIONAL = 3


class TipoData(IntEnum):
    """Forma de informar a data do tipo de evento."""

    UNICO = 1
    INICIO_FIM = 2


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


class TipoFeriado(IntEnum):
    """Valores de ``feriado_calendario.tipo``."""

    FIXO = 1
    MOVEL = 2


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
    REUNIAO_DE_APM = 17
    REUNIAO_DE_CONSELHO_DE_ESCOLA = 18
    REUNIAO_DE_RESPONSAVEIS = 19
    SONDAGEM = 20
    SUSPENSAO_ATIVIDADES = 21
    FORMACAO = 22
    CURSO = 23
    ENCONTRO_MENSAL = 24
    SEMINARIO = 25
    PALESTRA = 26
    REUNIAO = 27
    ITINERANCIA_PAAI = 28


class Mes(IntEnum):
    """Mês do ano."""

    JAN = 1
    FEV = 2
    MAR = 3
    ABR = 4
    MAI = 5
    JUN = 6
    JUL = 7
    AGO = 8
    SET = 9
    OUT = 10
    NOV = 11
    DEZ = 12


PERFIL_DIRETOR = UUID("46e1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_AD = UUID("45e1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_CP = UUID("44e1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_ADMIN_UE = UUID("42e1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_PAAI = UUID("4ae1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_CEFAI = UUID("4be1e074-37d6-e911-abd6-f81654fe895d")
PERFIL_COORDENADOR_POLO_FORMACAO = UUID("32c01a4f-b251-4a0f-933d-5b61c8b5ddbf")
