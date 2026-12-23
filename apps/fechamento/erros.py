"""Códigos e mensagens de erro do app fechamento."""

from enum import StrEnum
from typing import Final

from apps.abrangencia.constants import CODIGO_FORA_DA_ABRANGENCIA
from apps.core.excecoes import ErroDominio


class PeriodoFechamentoError(ErroDominio):
    """Impede uma operação inválida com períodos de fechamento."""


PERIODO_FECHAMENTO_APLICACAO_INVALIDA: Final = (
    "PERIODO_FECHAMENTO_APLICACAO_INVALIDA"
)
PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO: Final = (
    "PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO"
)
PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS: Final = (
    "PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS"
)
PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES: Final = (
    "PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES"
)
PERIODO_FECHAMENTO_DATAS_INVALIDAS: Final = (
    "PERIODO_FECHAMENTO_DATAS_INVALIDAS"
)
PERIODO_FECHAMENTO_BIMESTRES_AUSENTES: Final = (
    "PERIODO_FECHAMENTO_BIMESTRES_AUSENTES"
)
PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS: Final = (
    "PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS"
)
PERIODO_FECHAMENTO_PERIODO_INVALIDO: Final = (
    "PERIODO_FECHAMENTO_PERIODO_INVALIDO"
)
PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES: Final = (
    "PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES"
)
PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO: Final = (
    "PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO"
)
MENSAGEM_APLICACAO_INVALIDA: Final = (
    "Aplicação inválida para o período de fechamento."
)
MENSAGEM_CALENDARIO_NAO_ENCONTRADO: Final = (
    "Tipo de calendário não encontrado."
)
MENSAGEM_PERIODOS_NAO_ENCONTRADOS: Final = "Período escolar não encontrado."
MENSAGEM_PERIODOS_INCONSISTENTES: Final = (
    "Os períodos escolares do calendário estão incompletos ou duplicados."
)
MENSAGEM_BIMESTRES_AUSENTES: Final = (
    "Devem ser informados todos os períodos escolares do calendário."
)
MENSAGEM_BIMESTRES_DUPLICADOS: Final = (
    "O período escolar não pode ser informado mais de uma vez."
)
MENSAGEM_PERIODO_INVALIDO: Final = (
    "O período escolar informado não pertence ao tipo de calendário."
)
MENSAGEM_TIPO_EVENTO_FECHAMENTO_NAO_ENCONTRADO: Final = (
    "Tipo de evento de fechamento de bimestre não encontrado."
)


class CodigoErroReabertura(StrEnum):
    """Códigos de erro da reabertura de fechamento."""

    REABERTURA_NAO_ENCONTRADA = "REABERTURA_NAO_ENCONTRADA"
    CALENDARIO_NAO_ENCONTRADO = "CALENDARIO_NAO_ENCONTRADO"
    CALENDARIO_NAO_PODE_SER_ALTERADO = "CALENDARIO_NAO_PODE_SER_ALTERADO"
    UE_SEM_DRE = "UE_SEM_DRE"
    DRE_NAO_ENCONTRADA = "DRE_NAO_ENCONTRADA"
    UE_NAO_ENCONTRADA = "UE_NAO_ENCONTRADA"
    UE_FORA_DA_DRE = "UE_FORA_DA_DRE"
    PERIODO_INVALIDO = "PERIODO_INVALIDO"
    BIMESTRES_INVALIDOS = "BIMESTRES_INVALIDOS"
    SOBREPOSICAO_REABERTURA = "SOBREPOSICAO_REABERTURA"
    EXCLUSAO_SEM_REGISTROS = "EXCLUSAO_SEM_REGISTROS"


MENSAGENS_ERRO_REABERTURA = {
    CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA: (
        "Não foi possível localizar esta Reabertura de Fechamento."
    ),
    CodigoErroReabertura.CALENDARIO_NAO_ENCONTRADO: (
        "Não foi possível localizar o Tipo de Calendário."
    ),
    CodigoErroReabertura.CALENDARIO_NAO_PODE_SER_ALTERADO: (
        "O calendário da reabertura não pode ser alterado."
    ),
    CodigoErroReabertura.UE_SEM_DRE: "Informe a DRE ao informar a UE.",
    CodigoErroReabertura.DRE_NAO_ENCONTRADA: (
        "Não foi possível localizar a Dre."
    ),
    CodigoErroReabertura.UE_NAO_ENCONTRADA: (
        "Não foi possível localizar a UE."
    ),
    CodigoErroReabertura.UE_FORA_DA_DRE: (
        "A UE informada não pertence à DRE selecionada."
    ),
    CodigoErroReabertura.PERIODO_INVALIDO: (
        "A data início não pode ser maior que a data fim."
    ),
    CodigoErroReabertura.BIMESTRES_INVALIDOS: (
        "Informe ao menos um bimestre válido para este calendário."
    ),
    CodigoErroReabertura.SOBREPOSICAO_REABERTURA: (
        "Não é possível persistir pois já existe uma reabertura cadastrada "
        "que começa em {inicio} e termina em {fim}"
    ),
    CodigoErroReabertura.EXCLUSAO_SEM_REGISTROS: (
        "Não foram localizados fechamento(s) válido(s) para exclusão."
    ),
}


def mensagem_reabertura(codigo: CodigoErroReabertura, **valores: str) -> str:
    """Obtém a mensagem do código, preenchida com os valores.

    Args:
        codigo: Código do erro.
        **valores: Valores dos campos da mensagem, quando ela tem.

    Returns:
        Mensagem pronta para o usuário.
    """
    return MENSAGENS_ERRO_REABERTURA[codigo].format(**valores)


def erro_reabertura(
    codigo: CodigoErroReabertura, **valores: str
) -> ErroDominio:
    """Cria o erro de domínio com a mensagem padrão do código.

    Args:
        codigo: Código do erro.
        **valores: Valores dos campos da mensagem, quando ela tem.

    Returns:
        Erro pronto para ser levantado.
    """
    return ErroDominio(codigo.value, mensagem_reabertura(codigo, **valores))


MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA: Final = (
    "O seu perfil de usuário não permite esta operação nesta reabertura."
)


def erro_fora_da_abrangencia(mensagem: str) -> ErroDominio:
    """Cria o erro de quem atua fora da própria abrangência.

    Usa o mesmo código das demais recusas por abrangência, respondido
    com 403.

    Args:
        mensagem: Texto que diz o que ficou fora da abrangência.

    Returns:
        Erro pronto para ser levantado.
    """
    return ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, mensagem)
