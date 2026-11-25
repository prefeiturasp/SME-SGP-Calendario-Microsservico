"""Pontos de contato do app eventos com partes mantidas por outros apps.

Cada função daqui repassa a chamada à implementação do outro app. Com
``EVENTOS_CALENDARIO_PROVISORIO`` ligada, ``montar_calendario`` devolve um
calendário simplificado, lido do banco, no lugar do calendário do motor.
"""

from django.conf import settings

from apps.calendario.models import PeriodoEscolar, TipoCalendario
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    TipoCalendario as TipoCalendarioDominio,
)
from apps.motor_dias_letivos.repository import (
    montar_calendario as montar_calendario_do_motor,
)


def montar_calendario(
    tipo_calendario_id: int, ue_codigo: str | None = None
) -> Calendario:
    """Monta o calendário usado na validação do evento.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo monta o calendário da SME.

    Returns:
        Calendário do motor, ou o provisório quando a configuração está
        ligada.
    """
    if settings.EVENTOS_CALENDARIO_PROVISORIO:
        return _calendario_provisorio(tipo_calendario_id, ue_codigo)
    return montar_calendario_do_motor(tipo_calendario_id, ue_codigo)


def _calendario_provisorio(
    tipo_calendario_id: int, ue_codigo: str | None
) -> Calendario:
    """Monta um calendário só com o tipo e os bimestres.

    Não traz eventos nem feriados fixos; portanto as regras que dependem
    deles não encontram conflito.

    Args:
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE; nulo indica o calendário da SME.

    Returns:
        Calendário com os bimestres cadastrados; sem tipo cadastrado, o
        calendário vem sem bimestres.
    """
    tipo = TipoCalendario.objects.filter(
        id=tipo_calendario_id, excluido=False
    ).first()
    periodos = PeriodoEscolar.objects.filter(
        tipo_calendario_id=tipo_calendario_id
    ).order_by("bimestre")
    return Calendario(
        tipo=TipoCalendarioDominio(
            id=tipo_calendario_id,
            ano_letivo=tipo.ano_letivo if tipo else 0,
            periodo=(tipo.periodo if tipo else None) or 0,
            modalidade=(tipo.modalidade_id if tipo else None) or 0,
            semestre=tipo.semestre if tipo else None,
        ),
        ue_codigo=ue_codigo,
        bimestres=tuple(
            Bimestre(
                periodo.bimestre,
                periodo.periodo_inicio.date(),
                periodo.periodo_fim.date(),
            )
            for periodo in periodos
        ),
        eventos=(),
        feriados_fixos=(),
    )
