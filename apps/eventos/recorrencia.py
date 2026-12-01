"""Cálculo das datas de um evento que se repete.

Funções puras, sem acesso a banco. Os dias da semana seguem a numeração
do domingo (0) ao sábado (6).
"""

from calendar import monthrange
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from apps.core.excecoes import ErroDominio
from apps.eventos.constants import (
    DIA_MAXIMO_DO_MES,
    LIMITE_OCORRENCIAS_RECORRENCIA,
    PadraoRecorrencia,
    PadraoRecorrenciaMensal,
)
from apps.eventos.erros import MENSAGENS_ERRO_EVENTO, CodigoErroEvento

DIAS_NA_SEMANA = 7
SABADO = 6
ANO_MAXIMO = 9999


@dataclass(frozen=True)
class RegraRecorrencia:
    """Como e até quando o evento se repete.

    O dia de ocorrência vale só para o padrão mensal no dia; nos demais
    padrões mensais, vale o primeiro dos dias da semana informados.
    """

    padrao: PadraoRecorrencia
    data_inicio: date
    data_fim: date
    repete_a_cada: int
    dias_da_semana: tuple[int, ...] = ()
    padrao_mensal: PadraoRecorrenciaMensal | None = None
    dia_de_ocorrencia: int | None = None


def gerar_datas(
    regra: RegraRecorrencia, limite: int = LIMITE_OCORRENCIAS_RECORRENCIA
) -> list[date]:
    """Calcula as datas em que o evento se repete.

    Args:
        regra: Padrão e período da recorrência.
        limite: Máximo de datas permitidas.

    Returns:
        Datas em ordem crescente, de ``data_inicio`` a ``data_fim``
        inclusive; vazia quando o período termina antes de começar.

    Raises:
        ErroDominio: ``RECORRENCIA_INVALIDA`` quando a regra está
            incompleta ou fora dos valores aceitos;
            ``RECORRENCIA_EXCEDE_LIMITE`` quando gera mais datas que o
            limite.
    """
    _validar(regra)
    geradas = (
        _semanais(regra)
        if regra.padrao == PadraoRecorrencia.SEMANAL
        else _mensais(regra)
    )
    datas: list[date] = []
    for data in geradas:
        if len(datas) == limite:
            raise ErroDominio(
                CodigoErroEvento.RECORRENCIA_EXCEDE_LIMITE.value,
                MENSAGENS_ERRO_EVENTO[
                    CodigoErroEvento.RECORRENCIA_EXCEDE_LIMITE
                ],
            )
        datas.append(data)
    return datas


def _invalida(motivo: str) -> ErroDominio:
    """Cria o erro de recorrência inválida.

    Args:
        motivo: O que está errado na regra.

    Returns:
        Erro pronto para ser levantado.
    """
    return ErroDominio(CodigoErroEvento.RECORRENCIA_INVALIDA.value, motivo)


def _validar(regra: RegraRecorrencia) -> None:
    """Confere se a regra tem tudo que o padrão exige.

    Args:
        regra: Regra a conferir.

    Raises:
        ErroDominio: Quando falta ou sobra algum dado da regra.
    """
    if regra.repete_a_cada < 1:
        raise _invalida("O intervalo de repetição deve ser de ao menos 1.")
    if any(not 0 <= dia <= SABADO for dia in regra.dias_da_semana):
        raise _invalida("Os dias da semana devem ir de 0 (domingo) a 6.")
    if regra.padrao == PadraoRecorrencia.SEMANAL:
        if not regra.dias_da_semana:
            raise _invalida("Informe ao menos um dia da semana.")
        return
    if regra.padrao_mensal is None:
        raise _invalida("Informe o tipo de recorrência mensal.")
    if regra.padrao_mensal == PadraoRecorrenciaMensal.NO_DIA:
        dia = regra.dia_de_ocorrencia
        if dia is None or not 1 <= dia <= DIA_MAXIMO_DO_MES:
            raise _invalida("Informe o dia de ocorrência, de 1 a 31.")
    elif not regra.dias_da_semana:
        raise _invalida("Informe o dia da semana da recorrência mensal.")


def _numero_do_dia(data: date) -> int:
    """Converte o dia da semana para a numeração do domingo (0) ao sábado.

    Args:
        data: Data a converter.

    Returns:
        Número do dia da semana.
    """
    return (data.weekday() + 1) % DIAS_NA_SEMANA


def _semanais(regra: RegraRecorrencia) -> Iterator[date]:
    """Gera as datas de uma recorrência semanal.

    A primeira semana começa na data de início; as seguintes, no domingo,
    saltando ``repete_a_cada`` semanas.

    Args:
        regra: Regra semanal.

    Yields:
        Datas cujo dia da semana foi escolhido, em ordem crescente.
    """
    comeco = regra.data_inicio
    while comeco <= regra.data_fim:
        sabado = comeco + timedelta(days=SABADO - _numero_do_dia(comeco))
        for deslocamento in range(
            (min(sabado, regra.data_fim) - comeco).days + 1
        ):
            data = comeco + timedelta(days=deslocamento)
            if _numero_do_dia(data) in regra.dias_da_semana:
                yield data
        proxima = comeco + timedelta(days=DIAS_NA_SEMANA * regra.repete_a_cada)
        comeco = proxima - timedelta(days=_numero_do_dia(proxima))


def _mensais(regra: RegraRecorrencia) -> Iterator[date]:
    """Gera as datas de uma recorrência mensal.

    Meses em que o dia não existe, como 31 em abril, ficam sem ocorrência.

    Args:
        regra: Regra mensal.

    Yields:
        Datas dentro do período, em ordem crescente.
    """
    ano, mes = regra.data_inicio.year, regra.data_inicio.month
    while ano <= ANO_MAXIMO and date(ano, mes, 1) <= regra.data_fim:
        data = _data_do_mes(regra, ano, mes)
        if data is not None and regra.data_inicio <= data <= regra.data_fim:
            yield data
        ano, mes = divmod(ano * 12 + mes - 1 + regra.repete_a_cada, 12)
        mes += 1


def _data_do_mes(regra: RegraRecorrencia, ano: int, mes: int) -> date | None:
    """Acha a data da ocorrência em um mês.

    Args:
        regra: Regra mensal.
        ano: Ano do mês.
        mes: Mês, de 1 a 12.

    Returns:
        Data da ocorrência, ou nada quando o dia não existe no mês.
    """
    if regra.padrao_mensal == PadraoRecorrenciaMensal.NO_DIA:
        dia = regra.dia_de_ocorrencia or 1
        if dia > monthrange(ano, mes)[1]:
            return None
        return date(ano, mes, dia)
    dias = [
        date(ano, mes, dia)
        for dia in range(1, monthrange(ano, mes)[1] + 1)
        if _numero_do_dia(date(ano, mes, dia)) == regra.dias_da_semana[0]
    ]
    if regra.padrao_mensal == PadraoRecorrenciaMensal.ULTIMA:
        return dias[-1]
    return dias[int(regra.padrao_mensal or 0) - 1]
