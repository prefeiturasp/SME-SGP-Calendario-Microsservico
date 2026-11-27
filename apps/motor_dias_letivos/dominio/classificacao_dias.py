"""Classificação de cada data do calendário em letiva ou não letiva."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

from apps.core.constants import CodigoTipoEvento, EventoLetivo
from apps.motor_dias_letivos.constants import ORDEM_AVISOS, Aviso, Motivo
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Evento,
    TipoCalendario,
)
from apps.motor_dias_letivos.dominio.feriados import feriados_dos_anos
from apps.motor_dias_letivos.dominio.politicas_calendario import obter_politica
from apps.motor_dias_letivos.dominio.resultados import (
    ResultadoCalendario,
    ResultadoDia,
)

_SABADO = 5
_DOMINGO = 6


class Efeito(Enum):
    """Efeito de um evento sobre os dias que ele cobre."""

    TORNA_LETIVO = "TORNA_LETIVO"
    TIRA_O_DIA = "TIRA_O_DIA"
    NAO_ALTERA = "NAO_ALTERA"


def efeito_do_evento(evento: Evento) -> Efeito:
    """Retorna o efeito do evento na contagem de dias letivos.

    Args:
        evento: Evento aprovado do calendário.

    Returns:
        Efeito do evento nos dias que ele cobre.
    """
    if not evento.eh_da_sme and not evento.eh_da_ue:
        return Efeito.NAO_ALTERA
    if evento.tipo_codigo == CodigoTipoEvento.REUNIAO_PEDAGOGICA:
        return Efeito.TIRA_O_DIA
    if evento.tipo_codigo in (
        CodigoTipoEvento.RECREIO_NAS_FERIAS,
        CodigoTipoEvento.FECHAMENTO_BIMESTRE,
        CodigoTipoEvento.SONDAGEM,
        CodigoTipoEvento.LIBERACAO_EXCEPCIONAL,
        CodigoTipoEvento.REPOSICAO_DE_AULA,
        CodigoTipoEvento.REUNIAO_DE_APM,
        CodigoTipoEvento.REUNIAO_DE_CONSELHO_DE_ESCOLA,
        CodigoTipoEvento.REUNIAO_DE_RESPONSAVEIS,
    ):
        return Efeito.NAO_ALTERA
    if evento.letivo == EventoLetivo.SIM:
        return Efeito.TORNA_LETIVO
    if evento.letivo == EventoLetivo.NAO:
        return Efeito.TIRA_O_DIA
    return Efeito.NAO_ALTERA


def _ordem(evento: Evento) -> tuple[bool, bool, int]:
    """Retorna a chave de prioridade do evento.

    Args:
        evento: Evento que cobre a data.

    Returns:
        Chave em que a SME vem antes da UE e, no mesmo nível.
    """
    return (not evento.eh_da_sme, evento.id is None, evento.id or 0)


def _selecionar_evento_prioritario(eventos: Iterable[Evento]) -> Evento | None:
    """Seleciona o evento de maior prioridade.

    Args:
        eventos: Eventos candidatos a decidir a data.

    Returns:
        Evento de maior nível e mais antigo, ou None quando não há
        eventos.
    """
    ordenados = sorted(eventos, key=_ordem)
    return ordenados[0] if ordenados else None


def _evento_bloqueia_dia_letivo(evento: Evento) -> bool:
    """Verifica se o evento impede que a data seja letiva.

    Args:
        evento: Evento que cobre a data.

    Returns:
        True para evento não letivo da SME. O Feriado da SME não trava,
        porque aceita Liberação Excepcional.
    """
    if evento.tipo_codigo == CodigoTipoEvento.FERIADO:
        return False
    return evento.eh_da_sme and efeito_do_evento(evento) == Efeito.TIRA_O_DIA


@dataclass(frozen=True)
class _Data:
    """Dados de uma data usados para decidir se ela é letiva.

    Attributes:
        dia: Data classificada.
        bimestre: Número do bimestre que cobre a data; None fora de bimestre.
        feriado: Se a data é feriado (catálogo, móvel ou evento da SME).
        eventos: Eventos do escopo do calendário que cobrem a data.
        liberacao: Liberação Excepcional que vale para a data, se houver.
    """

    dia: date
    bimestre: int | None
    feriado: bool
    eventos: tuple[Evento, ...]
    liberacao: Evento | None

    def _com_efeito(self, efeito: Efeito) -> list[Evento]:
        """Lista os eventos da data com o efeito informado.

        Args:
            efeito: Efeito procurado.

        Returns:
            Eventos da data com esse efeito, na ordem recebida.
        """
        return [e for e in self.eventos if efeito_do_evento(e) == efeito]

    @property
    def letivos(self) -> list[Evento]:
        """Eventos da data que tornam o dia letivo."""
        return self._com_efeito(Efeito.TORNA_LETIVO)

    @property
    def travas(self) -> list[Evento]:
        """Eventos da SME que impedem a data de ser letiva."""
        return [
            evento
            for evento in self.eventos
            if _evento_bloqueia_dia_letivo(evento)
        ]

    @property
    def tirados_pela_ue(self) -> list[Evento]:
        """Eventos não letivos da UE que tiram a data."""
        return [e for e in self._com_efeito(Efeito.TIRA_O_DIA) if e.eh_da_ue]

    @property
    def feriado_da_sme(self) -> Evento | None:
        """Evento de Feriado da SME que cobre a data, se houver."""
        return _selecionar_evento_prioritario(
            e
            for e in self.eventos
            if e.tipo_codigo == CodigoTipoEvento.FERIADO and e.eh_da_sme
        )

    @property
    def domingo(self) -> bool:
        """Se a data cai num domingo."""
        return self.dia.weekday() == _DOMINGO

    @property
    def liberado(self) -> bool:
        """Se a data tem Liberação Excepcional, inclusive em feriado."""
        return self.liberacao is not None


_Decisao = tuple[bool, Motivo, Evento | None]


def _sem_evento_que_decida(data: _Data) -> _Decisao:
    """Decide a data só pelo calendário, sem evento.

    Args:
        data: Dados da data.

    Returns:
        Não letivo em feriado e fim de semana; letivo em dia útil.
    """
    if data.feriado:
        return False, Motivo.FERIADO, data.feriado_da_sme
    if data.dia.weekday() >= _SABADO:
        return False, Motivo.FIM_DE_SEMANA, None
    return True, Motivo.DIA_UTIL, None


def _com_evento_letivo(data: _Data, letivos: list[Evento]) -> _Decisao:
    """Decide a data que tem evento letivo.

    Args:
        data: Dados da data.
        letivos: Eventos letivos que cobrem a data.

    Returns:
        Letivo pelo evento prioritário. Em domingo ou feriado, só é
        letivo com Liberação Excepcional; sem ela, vale o calendário.
    """
    if data.domingo or data.feriado:
        if data.liberado:
            return True, Motivo.LIBERACAO_EXCEPCIONAL, data.liberacao
        return _sem_evento_que_decida(data)
    escolhido = min(letivos, key=_ordem)
    motivo = Motivo.EVENTO_SME if escolhido.eh_da_sme else Motivo.EVENTO_UE
    return True, motivo, escolhido


def _decidir(data: _Data) -> _Decisao:
    """Decide se a data é letiva, com o motivo e o evento.

    Args:
        data: Dados da data.

    Returns:
        Dia letivo, motivo e evento que decidiu a data.
    """
    if data.bimestre is None:
        return False, Motivo.FORA_DE_BIMESTRE, None
    trava = _selecionar_evento_prioritario(data.travas)
    if trava is not None:
        if (
            data.liberado
            and any(evento.eh_da_ue for evento in data.letivos)
            and not data.tirados_pela_ue
        ):
            return True, Motivo.LIBERACAO_EXCEPCIONAL, data.liberacao
        motivo = (
            Motivo.FERIADO
            if trava.tipo_codigo == CodigoTipoEvento.FERIADO
            else Motivo.EVENTO_SME
        )
        return False, motivo, trava
    tirado = _selecionar_evento_prioritario(data.tirados_pela_ue)
    if tirado is not None:
        return False, Motivo.EVENTO_UE, tirado
    letivos = data.letivos
    if letivos:
        return _com_evento_letivo(data, letivos)
    return _sem_evento_que_decida(data)


def _aviso(data: _Data) -> Aviso | None:
    """Retorna o aviso de evento letivo que não foi contado.

    Args:
        data: Dados da data.

    Returns:
        Primeiro aviso na ordem de ``ORDEM_AVISOS``, ou None quando a
        data não tem evento letivo ignorado.
    """
    letivos = data.letivos
    if not letivos:
        return None
    avisos = {
        Aviso.BLOQUEADO_PELA_SME: bool(data.travas)
        and not data.liberado
        and any(evento.eh_da_ue for evento in letivos),
        Aviso.NAO_LETIVO_PREVALECEU: bool(data.tirados_pela_ue),
        Aviso.DOMINGO_SEM_LIBERACAO: data.domingo and not data.liberado,
        Aviso.FERIADO_SEM_LIBERACAO: data.feriado and not data.liberado,
        Aviso.EVENTO_FORA_DO_BIMESTRE: data.bimestre is None,
    }
    return next((aviso for aviso in ORDEM_AVISOS if avisos[aviso]), None)


def _classificar_data(data: _Data) -> ResultadoDia:
    """Classifica uma data.

    Args:
        data: Dados da data.

    Returns:
        Decisão da data; o aviso só é preenchido quando ela não é letiva.
    """
    dia_letivo, motivo, evento = _decidir(data)
    return ResultadoDia(
        data=data.dia,
        dia_letivo=dia_letivo,
        motivo=motivo,
        evento_id=evento.id if evento else None,
        bimestre=data.bimestre,
        aviso=None if dia_letivo else _aviso(data),
    )


def _janela(calendario: Calendario) -> list[date]:
    """Lista as datas classificadas no calendário.

    Args:
        calendario: Calendário com o ano letivo.

    Returns:
        Todas as datas de 01/01 a 31/12 do ano letivo (ano civil).
    """
    ano = calendario.tipo.ano_letivo
    inicio = date(ano, 1, 1)
    fim = date(ano, 12, 31)
    return [inicio + timedelta(days=n) for n in range((fim - inicio).days + 1)]


def _eventos_do_escopo(calendario: Calendario) -> tuple[Evento, ...]:
    """Seleciona os eventos que contam no calendário.

    Args:
        calendario: Calendário da SME ou de uma UE.

    Returns:
        Eventos da SME e, no calendário de UE, os da própria UE. Eventos
        da DRE ficam de fora.
    """
    return tuple(
        evento
        for evento in calendario.eventos
        if evento.eh_da_sme
        or (evento.eh_da_ue and evento.ue_codigo == calendario.ue_codigo)
    )


def _bimestre_do_dia(bimestres: Sequence[Bimestre], dia: date) -> int | None:
    """Retorna o bimestre que cobre o dia.

    Args:
        bimestres: Bimestres do calendário, em ordem de número.
        dia: Data procurada.

    Returns:
        Número do bimestre, ou None quando o dia está fora de bimestre.
    """
    return next(
        (bimestre.numero for bimestre in bimestres if bimestre.cobre(dia)),
        None,
    )


def somar_totais(
    dias: Sequence[ResultadoDia], tipo: TipoCalendario
) -> ResultadoCalendario:
    """Soma os dias letivos já classificados de um calendário.

    Args:
        dias: Decisões das datas, em ordem.
        tipo: Tipo do calendário, que define a política e o semestre.

    Returns:
        Os dias com os totais por mês, bimestre, semestre e ano, o mínimo
        e os dias que faltam para atingi-lo.

    Raises:
        ErroDominio: ``PERIODO_SEM_POLITICA`` se o período do tipo de
            calendário não tem política.
    """
    politica = obter_politica(tipo.periodo)
    por_mes = {(dia.data.year, dia.data.month): 0 for dia in dias}
    numeros = sorted({d.bimestre for d in dias if d.bimestre is not None})
    por_bimestre = dict.fromkeys(numeros, 0)
    semestres = {
        numero: politica.semestre_do_bimestre(numero, tipo.semestre)
        for numero in numeros
    }
    por_semestre = {
        semestre: 0 for semestre in semestres.values() if semestre is not None
    }
    letivos = [dia for dia in dias if dia.dia_letivo]
    for dia in letivos:
        por_mes[(dia.data.year, dia.data.month)] += 1
    # Dia letivo sempre está em bimestre.
    for numero in (d.bimestre for d in letivos if d.bimestre is not None):
        por_bimestre[numero] += 1
        semestre = semestres[numero]
        if semestre is not None:
            por_semestre[semestre] += 1
    total = len(letivos)
    minimo = politica.minimo_dias_letivos
    return ResultadoCalendario(
        dias=tuple(dias),
        total=total,
        minimo=minimo,
        dias_faltantes=max(minimo - total, 0),
        por_mes=por_mes,
        por_bimestre=por_bimestre,
        por_semestre=por_semestre,
    )


def classificar_calendario(calendario: Calendario) -> ResultadoCalendario:
    """Classifica todas as datas do calendário e soma os dias letivos.

    Usa os eventos da SME e, quando o calendário tem UE, também os dela.
    As datas vão de 01/01 a 31/12 do ano letivo.

    Args:
        calendario: Calendário montado com bimestres, eventos e feriados.

    Returns:
        Uma decisão por data, em ordem, com os totais por mês, bimestre,
        semestre e ano.

    Raises:
        ErroDominio: ``PERIODO_SEM_POLITICA`` se o período do tipo de
            calendário não tem política.
    """
    janela = _janela(calendario)
    eventos = _eventos_do_escopo(calendario)
    feriados = feriados_dos_anos(
        {dia.year for dia in janela},
        calendario.eventos,
        calendario.feriados_fixos,
    )
    bimestres = sorted(calendario.bimestres, key=lambda b: b.numero)
    dias = [
        _classificar_data(
            _Data(
                dia=dia,
                bimestre=_bimestre_do_dia(bimestres, dia),
                feriado=dia in feriados,
                eventos=tuple(e for e in eventos if e.cobre(dia)),
                liberacao=_selecionar_evento_prioritario(
                    calendario.liberacoes(calendario.ue_codigo, dia)
                ),
            )
        )
        for dia in janela
    ]
    return somar_totais(dias, calendario.tipo)
