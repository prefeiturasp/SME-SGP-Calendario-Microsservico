"""Regras puras da reabertura de fechamento."""

from collections.abc import Iterable, Sequence
from datetime import date
from typing import Final

from apps.reaberturas.constants import (
    MODALIDADES_SEMESTRAIS,
    QUANTIDADE_BIMESTRES_ANUAL,
    QUANTIDADE_BIMESTRES_SEMESTRAL,
    ULTIMO_ANO_COM_QUATRO_BIMESTRES_SEMESTRAIS,
    Abrangencia,
)
from apps.reaberturas.erros import CodigoErroReabertura, erro_reabertura

FORMATO_DATA: Final = "%d/%m/%Y"


def quantidade_bimestres(modalidade_id: int | None, ano_letivo: int) -> int:
    """Informa quantos bimestres o calendário tem.

    EJA e CELP têm dois bimestres a partir de 2022; as demais
    modalidades, e EJA e CELP até 2021, têm quatro.

    Args:
        modalidade_id: Modalidade do tipo de calendário.
        ano_letivo: Ano letivo do tipo de calendário.

    Returns:
        Quantidade de bimestres do calendário.
    """
    if (
        modalidade_id in MODALIDADES_SEMESTRAIS
        and ano_letivo > ULTIMO_ANO_COM_QUATRO_BIMESTRES_SEMESTRAIS
    ):
        return QUANTIDADE_BIMESTRES_SEMESTRAL
    return QUANTIDADE_BIMESTRES_ANUAL


def abrangencia(dre_codigo: str | None, ue_codigo: str | None) -> Abrangencia:
    """Deriva o alcance da reabertura a partir da DRE e da UE.

    Args:
        dre_codigo: Código da DRE, ou nulo para toda a rede.
        ue_codigo: Código da UE, ou nulo para todas as UEs.

    Returns:
        ``REDE`` sem DRE, ``DRE`` com DRE e sem UE e ``UE`` com ambas.
    """
    if not dre_codigo:
        return Abrangencia.REDE
    if not ue_codigo:
        return Abrangencia.DRE
    return Abrangencia.UE


def validar_periodo(inicio: date, fim: date) -> None:
    """Confere se o início não passa do fim; datas iguais valem.

    Args:
        inicio: Primeiro dia da reabertura.
        fim: Último dia da reabertura.

    Raises:
        ErroDominio: ``PERIODO_INVALIDO`` quando o início é maior.
    """
    if inicio > fim:
        raise erro_reabertura(CodigoErroReabertura.PERIODO_INVALIDO)


def validar_bimestres(bimestres: Sequence[int], quantidade: int) -> None:
    """Confere os bimestres informados para o calendário.

    Args:
        bimestres: Bimestres a reabrir.
        quantidade: Quantidade de bimestres do calendário.

    Raises:
        ErroDominio: ``BIMESTRES_INVALIDOS`` quando a lista está vazia,
            repete um bimestre ou tem um fora de ``1..quantidade``.
    """
    if (
        not bimestres
        or len(set(bimestres)) != len(bimestres)
        or any(not 1 <= numero <= quantidade for numero in bimestres)
    ):
        raise erro_reabertura(CodigoErroReabertura.BIMESTRES_INVALIDOS)


def intervalos_se_cruzam(
    inicio: date, fim: date, outro_inicio: date, outro_fim: date
) -> bool:
    """Informa se dois períodos têm algum dia em comum.

    As bordas contam: um período que termina no dia em que o outro
    começa cruza com ele.

    Args:
        inicio: Início do primeiro período.
        fim: Fim do primeiro período.
        outro_inicio: Início do segundo período.
        outro_fim: Fim do segundo período.

    Returns:
        Verdadeiro quando há dia em comum.
    """
    return inicio <= outro_fim and outro_inicio <= fim


def validar_sobreposicao(
    inicio: date, fim: date, existentes: Iterable[tuple[date, date]]
) -> None:
    """Recusa o período que cruza com outra reabertura do mesmo escopo.

    Args:
        inicio: Início da reabertura a gravar.
        fim: Fim da reabertura a gravar.
        existentes: Períodos das outras reaberturas do mesmo calendário
            e escopo, em ordem de início.

    Raises:
        ErroDominio: ``SOBREPOSICAO_REABERTURA`` com as datas da
            primeira reabertura que cruza.
    """
    for outro_inicio, outro_fim in existentes:
        if intervalos_se_cruzam(inicio, fim, outro_inicio, outro_fim):
            raise erro_reabertura(
                CodigoErroReabertura.SOBREPOSICAO_REABERTURA,
                inicio=outro_inicio.strftime(FORMATO_DATA),
                fim=outro_fim.strftime(FORMATO_DATA),
            )
