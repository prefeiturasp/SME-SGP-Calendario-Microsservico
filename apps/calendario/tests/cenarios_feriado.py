"""Dados e apoio para os testes de tipo de feriado."""

from datetime import date

from apps.calendario.constants import AbrangenciaFeriado
from apps.calendario.models import FeriadoCalendario, TipoCalendario
from apps.core.constants import TipoFeriado
from apps.eventos.models import Evento, EventoTipo


def criar_feriado(
    nome: str = "Natal",
    abrangencia: int = AbrangenciaFeriado.NACIONAL,
    data_feriado: date = date(1900, 12, 25),
    tipo: int = TipoFeriado.FIXO,
    ativo: bool = True,
    excluido: bool = False,
) -> FeriadoCalendario:
    """Grava um tipo de feriado direto pelo ORM.

    Args:
        nome: Nome do feriado.
        abrangencia: Código da abrangência.
        data_feriado: Data gravada.
        tipo: Código do tipo.
        ativo: Situação.
        excluido: Exclusão lógica.

    Returns:
        O registro gravado.
    """
    feriado = FeriadoCalendario(
        nome=nome,
        abrangencia=abrangencia,
        data_feriado=data_feriado,
        tipo=tipo,
        ativo=ativo,
        excluido=excluido,
    )
    feriado.marcar_criacao()
    feriado.save()
    return feriado


def vincular_evento(
    feriado: FeriadoCalendario, excluido: bool = False
) -> None:
    """Grava um evento ligado ao tipo de feriado por ``feriado_id``.

    Args:
        feriado: Tipo de feriado do evento.
        excluido: Exclusão lógica do evento.
    """
    tipo_calendario = TipoCalendario.objects.create(
        ano_letivo=2026, nome=f"Calendário {feriado.pk}"
    )
    tipo_evento = EventoTipo.objects.create(
        descricao="Feriado",
        local_ocorrencia=1,
        tipo_data=1,
        letivo=2,
        codigo=1,
    )
    Evento.objects.create(
        nome=feriado.nome,
        data_inicio=date(2026, 12, 25),
        letivo="2",
        feriado_id=feriado.pk,
        tipo_calendario=tipo_calendario,
        tipo_evento=tipo_evento,
        excluido=excluido,
    )
