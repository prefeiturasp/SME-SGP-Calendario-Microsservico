"""Leitura do calendário e gravação da visão de dias letivos no banco."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from django.db import IntegrityError, connection, transaction
from django.db.models import QuerySet

from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import StatusEvento, TipoFeriado
from apps.core.excecoes import ErroDominio
from apps.core.libs.datas import datetime_em_utc
from apps.motor_dias_letivos import queries
from apps.motor_dias_letivos.constants import MENSAGENS_ERRO, CodigoErro
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Evento,
    FeriadoFixo,
    TipoCalendario,
)
from apps.motor_dias_letivos.dominio.resultados import (
    ResultadoCalendario,
    ResultadoDia,
)
from apps.motor_dias_letivos.models import VisaoCalendario, VisaoCalendarioDia

_FERIADO_FIXO = str(TipoFeriado.FIXO.value)

_LETIVO_AUSENTE = 0


def _consultar(
    sql: str, parametros: Sequence[int | str | None]
) -> list[tuple[Any, ...]]:
    """Executa uma consulta SQL parametrizada e retorna as linhas obtidas."""
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        linhas: list[tuple[Any, ...]] = cursor.fetchall()
    return linhas


def _para_data(valor: date) -> date:
    """Retorna apenas a data quando o valor inclui horário."""
    return valor.date() if isinstance(valor, datetime) else valor


def obter_tipo_calendario(tipo_calendario_id: int) -> TipoCalendario:
    """Retorna o tipo de calendário que não foi excluído.

    Args:
        tipo_calendario_id: Id do tipo de calendário.

    Returns:
        Identificador, ano letivo, período, modalidade e semestre do tipo.

    Raises:
        ErroDominio: ``CALENDARIO_NAO_ENCONTRADO`` se o tipo não existe ou
            foi excluído.
    """
    linhas = _consultar(queries.SQL_TIPO_CALENDARIO, [tipo_calendario_id])
    if not linhas:
        codigo = CodigoErro.CALENDARIO_NAO_ENCONTRADO
        raise ErroDominio(codigo, MENSAGENS_ERRO[codigo])
    tipo_id, ano_letivo, periodo, modalidade, semestre = linhas[0]
    return TipoCalendario(tipo_id, ano_letivo, periodo, modalidade, semestre)


def _bimestres(tipo_calendario_id: int) -> tuple[Bimestre, ...]:
    """Lista os bimestres cadastrados para o tipo de calendário."""
    return tuple(
        Bimestre(numero, _para_data(inicio), _para_data(fim))
        for numero, inicio, fim in _consultar(
            queries.SQL_BIMESTRES, [tipo_calendario_id]
        )
    )


def _montar_evento_da_consulta(linha: tuple[Any, ...]) -> Evento:
    """Monta um evento a partir da consulta de eventos do calendário.

    Args:
        linha: Registro retornado pela consulta de eventos.

    Returns:
        Evento com letividade zero quando ausente e data final igual à
        inicial quando não informada.
    """
    evento_id, codigo, tipo_letivo, local, letivo, inicio, fim, dre, ue = linha
    return Evento(
        id=evento_id,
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
    """Lista os eventos aprovados aplicáveis ao calendário.

    Args:
        tipo_calendario_id: Identificador do tipo de calendário.
        ue_codigo: Código da UE ou None para consultar apenas a SME.

    Returns:
        Eventos da SME e, quando a UE é informada, também os dessa UE.
    """
    linhas = _consultar(
        queries.SQL_EVENTOS,
        [tipo_calendario_id, StatusEvento.APROVADO, ue_codigo],
    )
    return tuple(_montar_evento_da_consulta(linha) for linha in linhas)


def _feriados_fixos() -> tuple[FeriadoFixo, ...]:
    """Lista os feriados fixos pelo dia e mês, com nome vazio se ausente."""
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
        tipo=obter_tipo_calendario(tipo_calendario_id),
        ue_codigo=ue_codigo,
        bimestres=_bimestres(tipo_calendario_id),
        eventos=_eventos(tipo_calendario_id, ue_codigo),
        feriados_fixos=_feriados_fixos(),
    )


def ultima_alteracao(
    tipo_calendario_id: int, ue_codigo: str | None
) -> datetime:
    """Retorna a última criação ou alteração dos dados lidos pela visão.

    Args:
        tipo_calendario_id: Id de um tipo de calendário existente.
        ue_codigo: Código da UE; nulo considera só os eventos da SME.

    Returns:
        Instante mais recente em UTC.
    """
    linhas = _consultar(
        queries.SQL_ALTERACOES,
        [
            tipo_calendario_id,
            tipo_calendario_id,
            tipo_calendario_id,
            ue_codigo,
        ],
    )
    return max(
        datetime_em_utc(valor)
        for linha in linhas
        for valor in linha
        if valor is not None
    )


def _dre_da_ue(ue_codigo: str) -> str | None:
    """Retorna a DRE da UE.

    Args:
        ue_codigo: Código da UE.

    Returns:
        Código da DRE do evento mais recente da UE, ou None se não houver
        evento com DRE.
    """
    linhas = _consultar(queries.SQL_DRE_DA_UE, [ue_codigo])
    return linhas[0][0] if linhas else None


def _visoes(
    tipo_calendario_id: int, ue_codigo: str | None
) -> QuerySet[VisaoCalendario]:
    """Filtra a visão do calendário.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo filtra a visão da SME.

    Returns:
        Consulta com no máximo uma visão, inclusive a marcada como excluída.
    """
    return VisaoCalendario.objects.filter(
        tipo_calendario_id=tipo_calendario_id, ue_codigo=ue_codigo
    )


def _existe_visao(tipo_calendario_id: int, ue_codigo: str | None) -> bool:
    """Verifica se o escopo já tem a linha da visão.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo indica a visão da SME.

    Returns:
        True quando a linha existe, mesmo marcada como excluída.
    """
    return _visoes(tipo_calendario_id, ue_codigo).exists()


def _criar_visao(
    tipo_calendario_id: int,
    ue_codigo: str | None,
    usuario: UsuarioAuditoria,
) -> bool:
    """Cria a linha da visão do calendário.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo cria a visão da SME.
        usuario: Quem pediu a geração.

    Returns:
        True se esta geração criou a visão ou False se outra geração
        a criou simultaneamente.
    """
    visao = VisaoCalendario(
        tipo_calendario_id=tipo_calendario_id,
        ue_codigo=ue_codigo,
        dre_codigo=_dre_da_ue(ue_codigo) if ue_codigo else None,
        total_dias_letivos=0,
        minimo_dias_letivos=0,
        dias_faltantes=0,
        ultima_alteracao=ultima_alteracao(tipo_calendario_id, ue_codigo),
    )
    visao.marcar_criacao(usuario)
    try:
        with transaction.atomic():
            visao.save()
    except IntegrityError:
        return False
    return True


def travar_visao(
    tipo_calendario_id: int,
    ue_codigo: str | None,
    usuario: UsuarioAuditoria,
) -> tuple[int, bool]:
    """Bloqueia a visão para gravação, criando-a se necessário.

    Args:
        tipo_calendario_id: Id de um tipo de calendário existente.
        ue_codigo: Código da UE; nulo indica a visão da SME.
        usuario: Quem pediu a geração, gravado se a linha for criada.

    Returns:
        Identificador da visão e indicação de que foi criada nesta geração.
    """
    criada = False
    if not _existe_visao(tipo_calendario_id, ue_codigo):
        criada = _criar_visao(tipo_calendario_id, ue_codigo, usuario)
    visao = _visoes(tipo_calendario_id, ue_codigo).select_for_update().get()
    return visao.id, criada


def _cabecalho(visao: VisaoCalendario) -> dict[str, Any]:
    """Monta o cabeçalho devolvido pela gravação e pela leitura.

    Args:
        visao: Visão gravada.

    Returns:
        Escopo, totais, mínimo, dias que faltam e última alteração.
    """
    return {
        "tipo_calendario_id": visao.tipo_calendario_id,
        "ue_codigo": visao.ue_codigo,
        "total_dias_letivos": visao.total_dias_letivos,
        "minimo_dias_letivos": visao.minimo_dias_letivos,
        "dias_faltantes": visao.dias_faltantes,
        "ultima_alteracao": visao.ultima_alteracao,
    }


def gravar_visao(
    visao_id: int,
    criada: bool,
    resultado: ResultadoCalendario,
    usuario: UsuarioAuditoria,
) -> dict[str, Any]:
    """Substitui os dias e os totais da visão travada.

    Args:
        visao_id: Id devolvido por ``travar_visao``.
        criada: Se a visão foi criada nesta geração; senão, a alteração é
            registrada na auditoria.
        resultado: Classificação do calendário.
        usuario: Quem pediu a geração.

    Returns:
        Cabeçalho gravado.
    """
    visao = VisaoCalendario.objects.get(id=visao_id)
    visao.dias.all().delete()
    VisaoCalendarioDia.objects.bulk_create(
        VisaoCalendarioDia(
            visao_calendario=visao,
            data=dia.data,
            dia_letivo=dia.dia_letivo,
            motivo=dia.motivo,
            evento_id=dia.evento_id,
            bimestre=dia.bimestre,
            aviso=dia.aviso,
        )
        for dia in resultado.dias
    )
    visao.total_dias_letivos = resultado.total
    visao.minimo_dias_letivos = resultado.minimo
    visao.dias_faltantes = resultado.dias_faltantes
    visao.ultima_alteracao = ultima_alteracao(
        visao.tipo_calendario_id, visao.ue_codigo
    )
    visao.excluido = False
    if not criada:
        visao.marcar_alteracao(usuario)
    visao.save()
    return _cabecalho(visao)


def _visao_ativa(
    tipo_calendario_id: int, ue_codigo: str | None
) -> VisaoCalendario | None:
    """Retorna a visão gravada e não excluída do calendário.

    Args:
        tipo_calendario_id: Calendário da visão.
        ue_codigo: UE da visão; sem UE, a visão da SME.

    Returns:
        Visão encontrada, ou ``None`` quando não existe.
    """
    return (
        _visoes(tipo_calendario_id, ue_codigo).exclude(excluido=True).first()
    )


def ler_totais_da_visao(
    tipo_calendario_id: int,
    ue_codigo: str | None,
    dre_codigo: str | None = None,
) -> dict[str, Any] | None:
    """Lê os totais da visão gravada, sem os dias.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo lê a visão da SME.
        dre_codigo: Código da DRE da UE; a visão da UE só é lida quando
            foi gravada com essa DRE.

    Returns:
        Total de dias letivos, mínimo e dias que faltam; nulo se a visão
        não existe ou está marcada como excluída.
    """
    visoes = _visoes(tipo_calendario_id, ue_codigo).exclude(excluido=True)
    if ue_codigo is not None:
        visoes = visoes.filter(dre_codigo=dre_codigo)
    visao = visoes.first()
    return None if visao is None else _cabecalho(visao)


def ler_visao(
    tipo_calendario_id: int, ue_codigo: str | None
) -> tuple[dict[str, Any], tuple[ResultadoDia, ...]] | None:
    """Lê a visão gravada, sem recalcular.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo lê a visão da SME.

    Returns:
        Cabeçalho e dias em ordem de data; nulo se a visão não existe ou
        está marcada como excluída.
    """
    visao = _visao_ativa(tipo_calendario_id, ue_codigo)
    if visao is None:
        return None
    dias = tuple(
        ResultadoDia(
            data=dia.data,
            dia_letivo=dia.dia_letivo,
            motivo=dia.motivo,
            evento_id=dia.evento_id,
            bimestre=dia.bimestre,
            aviso=dia.aviso,
        )
        for dia in visao.dias.order_by("data")
    )
    return _cabecalho(visao), dias


def ues_com_visao(tipo_calendario_id: int) -> list[str]:
    """Lista as UEs que têm visão gravada e não excluída, em ordem."""
    codigos = (
        VisaoCalendario.objects.filter(tipo_calendario_id=tipo_calendario_id)
        .exclude(excluido=True)
        .order_by("ue_codigo")
        .values_list("ue_codigo", flat=True)
    )
    return [codigo for codigo in codigos if codigo is not None]
