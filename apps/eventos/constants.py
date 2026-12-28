"""Códigos de domínio dos eventos do Calendário Escolar."""

from enum import IntEnum

from apps.core.constants import (
    PERFIL_AD,
    PERFIL_ADMIN_UE,
    PERFIL_CEFAI,
    PERFIL_COORDENADOR_POLO_FORMACAO,
    PERFIL_CP,
    PERFIL_DIRETOR,
    PERFIL_PAAI,
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)

TAMANHO_MAXIMO_NOME = 200
TAMANHO_MAXIMO_DESCRICAO = 500
LIMITE_OCORRENCIAS_RECORRENCIA = 400
DIA_MAXIMO_DO_MES = 31
NOME_TODAS = "Todas"
TIPO_ESCOLA_NAO_INFORMADO = 0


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
MENSAGEM_NIVEL_DRE_EXIGE_UE = (
    "O seu perfil de usuário só permite esta operação em eventos das "
    "suas UEs. Informe a UE."
)

# Tipos de evento que exigem descrição.
TIPOS_DESCRICAO_OBRIGATORIA = frozenset(
    {
        CodigoTipoEvento.REUNIAO_PEDAGOGICA,
        CodigoTipoEvento.REUNIAO_DE_APM,
        CodigoTipoEvento.REUNIAO_DE_CONSELHO_DE_ESCOLA,
    }
)

TIPOS_BIMESTRE_OBRIGATORIO = frozenset({CodigoTipoEvento.FECHAMENTO_BIMESTRE})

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

PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE = frozenset(
    {PERFIL_DIRETOR, PERFIL_AD, PERFIL_CP, PERFIL_ADMIN_UE}
)
PERFIS_GESTAO_QUE_VEEM_PENDENTES = frozenset(
    {PERFIL_DIRETOR, PERFIL_AD, PERFIL_CP, PERFIL_COORDENADOR_POLO_FORMACAO}
)
PERFIS_QUE_VEEM_ITINERANCIA_PAAI = frozenset(
    {PERFIL_PAAI, PERFIL_CEFAI, PERFIL_CP, PERFIL_AD, PERFIL_DIRETOR}
)
