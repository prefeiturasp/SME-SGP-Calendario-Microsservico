"""Códigos e mensagens de erro da reabertura de fechamento."""

from enum import StrEnum

from apps.core.excecoes import ErroDominio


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
