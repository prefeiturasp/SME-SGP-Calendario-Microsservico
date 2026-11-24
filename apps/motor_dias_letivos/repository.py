"""Leitura de um calendário completo do banco."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from django.db import connection

from apps.core.constants import StatusEvento, TipoFeriado
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos import queries
from apps.motor_dias_letivos.constants import MENSAGENS_ERRO, CodigoErro
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Evento,
    FeriadoFixo,
    TipoCalendario,
)

_FERIADO_FIXO = str(TipoFeriado.FIXO.value)

_LETIVO_AUSENTE = 0


def _consultar(
    sql: str, parametros: Sequence[int | str | None]
) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        linhas: list[tuple[Any, ...]] = cursor.fetchall()
    return linhas


def _para_data(valor: date) -> date:
    return valor.date() if isinstance(valor, datetime) else valor


def _tipo_calendario(tipo_calendario_id: int) -> TipoCalendario:
    linhas = _consultar(queries.SQL_TIPO_CALENDARIO, [tipo_calendario_id])
    if not linhas:
        codigo = CodigoErro.CALENDARIO_NAO_ENCONTRADO
        raise ErroDominio(codigo, MENSAGENS_ERRO[codigo])
    id, ano_letivo, periodo, modalidade, semestre = linhas[0]
    return TipoCalendario(id, ano_letivo, periodo, modalidade, semestre)


def _bimestres(tipo_calendario_id: int) -> tuple[Bimestre, ...]:
    return tuple(
        Bimestre(numero, _para_data(inicio), _para_data(fim))
        for numero, inicio, fim in _consultar(
            queries.SQL_BIMESTRES, [tipo_calendario_id]
        )
    )


def _montar_evento_da_consulta(linha: tuple[Any, ...]) -> Evento:
    (id, codigo, tipo_letivo, local, letivo, inicio, fim, dre, ue) = linha
    return Evento(
        id=id,
        tipo_codigo=codigo,
        tipo_letivo=tipo_letivo,
        tipo_local_ocorrencia=local,
        letivo=_LETIVO_AUSENTE if letivo is None else letivo,
        inicio=_para_data(inicio),
        fim=_para_data(fim or inicio),
        dre_codigo=dre,
        ue_codigo=ue,
    )


def _eventos(
    tipo_calendario_id: int, ue_codigo: str | None
) -> tuple[Evento, ...]:
    linhas = _consultar(
        queries.SQL_EVENTOS,
        [tipo_calendario_id, StatusEvento.APROVADO, ue_codigo],
    )
    return tuple(_montar_evento_da_consulta(linha) for linha in linhas)


def _feriados_fixos() -> tuple[FeriadoFixo, ...]:
    return tuple(
        FeriadoFixo(dia=data.day, mes=data.month, nome=nome or "")
        for data, nome in _consultar(
            queries.SQL_FERIADOS_FIXOS, [_FERIADO_FIXO]
        )
    )


def montar_calendario(
    tipo_calendario_id: int, ue_codigo: str | None = None
) -> Calendario:
    """Monta o calendário com bimestres, eventos e feriados fixos.

    Traz só eventos aprovados, não excluídos e de tipo ativo: os da SME
    e, quando ``ue_codigo`` é informado, também os da UE.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo monta o calendário da SME.

    Returns:
        Calendário pronto para o motor.

    Raises:
        ErroDominio: ``CALENDARIO_NAO_ENCONTRADO`` se o tipo não existe ou
            foi excluído.
    """
    return Calendario(
        tipo=_tipo_calendario(tipo_calendario_id),
        ue_codigo=ue_codigo,
        bimestres=_bimestres(tipo_calendario_id),
        eventos=_eventos(tipo_calendario_id, ue_codigo),
        feriados_fixos=_feriados_fixos(),
    )
