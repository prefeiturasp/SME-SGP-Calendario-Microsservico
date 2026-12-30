"""Geração e consulta da visão de dias letivos do calendário."""

import logging
from collections.abc import Callable, Iterable
from datetime import datetime
from functools import partial
from typing import Any

from django.db import transaction

from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos import repository
from apps.motor_dias_letivos.constants import MENSAGENS_ERRO, CodigoErro
from apps.motor_dias_letivos.dominio.classificacao_dias import (
    classificar_calendario,
    somar_totais,
)
from apps.motor_dias_letivos.dominio.dados_calendario import Escopo
from apps.motor_dias_letivos.dominio.politicas_calendario import obter_politica
from apps.motor_dias_letivos.dominio.resultados import (
    ResultadoCalendario,
    ResultadoDia,
)

logger = logging.getLogger(__name__)


def _erro(codigo: CodigoErro, detalhes: Iterable[object] = ()) -> ErroDominio:
    """Cria o erro do domínio com a mensagem padrão do código.

    Args:
        codigo: Código do erro.
        detalhes: Itens que explicam o erro, como as violações.

    Returns:
        Erro pronto para ser lançado.
    """
    return ErroDominio(codigo, MENSAGENS_ERRO[codigo], detalhes)


def _com_data_em_texto(cabecalho: dict[str, Any]) -> dict[str, Any]:
    """Converte a última alteração do cabeçalho para texto ISO.

    Args:
        cabecalho: Cabeçalho lido ou gravado.

    Returns:
        Cópia do cabeçalho com a data em texto, no horário de São Paulo e
        sem fuso, como gravado no banco.
    """
    ultima: datetime = cabecalho["ultima_alteracao"]
    return {**cabecalho, "ultima_alteracao": ultima.isoformat()}


def _dia_em_dict(dia: ResultadoDia) -> dict[str, Any]:
    """Converte a decisão de uma data para tipos simples.

    Args:
        dia: Decisão da data.

    Returns:
        Data em texto ISO, motivo e aviso em texto.
    """
    return {
        "data": dia.data.isoformat(),
        "dia_letivo": dia.dia_letivo,
        "motivo": str(dia.motivo),
        "evento_id": dia.evento_id,
        "bimestre": dia.bimestre,
        "aviso": None if dia.aviso is None else str(dia.aviso),
    }


def _totais_em_listas(totais: ResultadoCalendario) -> dict[str, Any]:
    """Converte os totais por mês, bimestre e semestre em listas.

    Args:
        totais: Totais somados dos dias gravados.

    Returns:
        Listas ordenadas de totais por mês, bimestre e semestre.
    """
    return {
        "por_mes": [
            {"ano": ano, "mes": mes, "total": total}
            for (ano, mes), total in sorted(totais.por_mes.items())
        ],
        "por_bimestre": [
            {"bimestre": numero, "total": total}
            for numero, total in sorted(totais.por_bimestre.items())
        ],
        "por_semestre": [
            {"semestre": numero, "total": total}
            for numero, total in sorted(totais.por_semestre.items())
        ],
    }


class ServicoVisaoCalendario:
    """Gera, grava e consulta a visão de dias letivos de um calendário."""

    def calcular(
        self, tipo_calendario_id: int, ue_codigo: str | None = None
    ) -> ResultadoCalendario:
        """Classifica as datas do calendário, sem gravar.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            ue_codigo: Código da UE; nulo calcula a visão da SME.

        Returns:
            Decisão de cada data e totais.

        Raises:
            ErroDominio: ``CALENDARIO_NAO_ENCONTRADO``,
                ``CALENDARIO_SEM_BIMESTRES`` ou ``BIMESTRES_INVALIDOS``,
                este com as violações em ``detalhes``.
        """
        calendario = repository.montar_calendario(
            tipo_calendario_id, ue_codigo
        )
        if not calendario.bimestres:
            raise _erro(CodigoErro.CALENDARIO_SEM_BIMESTRES)
        politica = obter_politica(calendario.tipo.periodo)
        violacoes = politica.validar_bimestres(
            calendario.bimestres, calendario.tipo.ano_letivo
        )
        if violacoes:
            raise _erro(CodigoErro.BIMESTRES_INVALIDOS, violacoes)
        return classificar_calendario(calendario)

    def gerar(
        self,
        tipo_calendario_id: int,
        ue_codigo: str | None = None,
        usuario: UsuarioAuditoria | None = None,
    ) -> dict[str, Any]:
        """Calcula e grava a visão do calendário da SME ou de uma UE.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            ue_codigo: Código da UE; nulo gera a visão da SME.
            usuario: Quem pediu a geração; sem usuário, vale o sistema.

        Returns:
            Total, mínimo e dias que faltam.

        Raises:
            ErroDominio: ``CALENDARIO_NAO_ENCONTRADO``,
                ``CALENDARIO_SEM_BIMESTRES`` ou ``BIMESTRES_INVALIDOS``.
        """
        usuario = usuario or SISTEMA
        with transaction.atomic():
            repository.obter_tipo_calendario(tipo_calendario_id)
            visao_id, criada = repository.travar_visao(
                tipo_calendario_id, ue_codigo, usuario
            )
            resultado = self.calcular(tipo_calendario_id, ue_codigo)
            cabecalho = repository.gravar_visao(
                visao_id, criada, resultado, usuario
            )
        return _com_data_em_texto(cabecalho)

    def consultar(
        self, tipo_calendario_id: int, ue_codigo: str | None = None
    ) -> dict[str, Any]:
        """Retorna a visão gravada, sem recalcular.

        Sem visão própria, a UE recebe a visão da SME, com ``ue_codigo``
        nulo.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            ue_codigo: Código da UE; nulo consulta a visão da SME.

        Returns:
            Totais por mês, bimestre e semestre e os dias.

        Raises:
            ErroDominio: ``VISAO_NAO_GERADA`` se não há visão gravada;
                ``CALENDARIO_NAO_ENCONTRADO`` se o tipo foi excluído.
        """
        cabecalho, dias = _ler_da_ue_ou_da_sme(
            repository.ler_visao, tipo_calendario_id, ue_codigo
        )
        tipo = repository.obter_tipo_calendario(tipo_calendario_id)
        return {
            **_com_data_em_texto(cabecalho),
            **_totais_em_listas(somar_totais(dias, tipo)),
            "dias": [_dia_em_dict(dia) for dia in dias],
        }

    def consultar_dias_letivos(
        self,
        tipo_calendario_id: int,
        abrangencia: AbrangenciaVigente,
        dre_codigo: str | None = None,
        ue_codigo: str | None = None,
    ) -> dict[str, int | bool]:
        """Retorna o total de dias letivos da visão gravada.

        Sem UE, ou com UE sem visão própria na DRE informada, vale a visão
        da SME. Evento da DRE não muda a contagem.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            abrangencia: DREs e UEs que o perfil do usuário alcança.
            dre_codigo: Código da DRE consultada.
            ue_codigo: Código da UE consultada.

        Returns:
            Total de dias letivos e se ele está abaixo do mínimo.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência ou
                ``VISAO_NAO_GERADA``.
        """
        abrangencia.conferir_visao(dre_codigo, ue_codigo)
        cabecalho = _ler_da_ue_ou_da_sme(
            partial(repository.ler_totais_da_visao, dre_codigo=dre_codigo),
            tipo_calendario_id,
            ue_codigo,
        )
        return {
            "dias": cabecalho["total_dias_letivos"],
            "esta_abaixo_permitido": cabecalho["dias_faltantes"] > 0,
        }


def _ler_da_ue_ou_da_sme[
    Lida
](
    ler: Callable[[int, str | None], Lida | None],
    tipo_calendario_id: int,
    ue_codigo: str | None,
) -> Lida:
    """Lê a visão da UE ou, sem ela, a da SME.

    Args:
        ler: Leitura do repository para um calendário e uma UE.
        tipo_calendario_id: Id do tipo de calendário.
        ue_codigo: Código da UE.

    Returns:
        O que a leitura devolveu.

    Raises:
        ErroDominio: ``VISAO_NAO_GERADA`` se não há visão gravada.
    """
    lida = ler(tipo_calendario_id, ue_codigo)
    if lida is None and ue_codigo is not None:
        lida = ler(tipo_calendario_id, None)
    if lida is None:
        raise _erro(CodigoErro.VISAO_NAO_GERADA)
    return lida


def _visoes_afetadas(
    escopos: Iterable[Escopo],
) -> list[tuple[int, str | None]]:
    """Lista as visões que precisam ser regeradas.

    Args:
        escopos: Escopos informados na mudança.

    Returns:
        Cada escopo uma vez, na ordem recebida. Escopo da SME traz também
        as UEs do calendário que já têm visão.
    """
    afetadas: dict[tuple[int, str | None], None] = {}
    for escopo in escopos:
        tipo = escopo.tipo_calendario_id
        afetadas[(tipo, escopo.ue_codigo)] = None
        if escopo.ue_codigo is None:
            for ue in repository.ues_com_visao(tipo):
                afetadas[(tipo, ue)] = None
    return list(afetadas)


def _regerar(escopos: list[Escopo]) -> None:
    """Regera as visões afetadas pela mudança.

    Erro do domínio numa visão vai para o log e não impede as demais.

    Args:
        escopos: Escopos informados na mudança.
    """
    servico = ServicoVisaoCalendario()
    for tipo, ue in _visoes_afetadas(escopos):
        try:
            servico.gerar(tipo, ue)
        except ErroDominio as erro:
            logger.warning(
                "Visão do calendário %s (UE %s) não gerada: %s",
                tipo,
                ue,
                erro.codigo,
            )


def registrar_mudanca_no_calendario(
    antes: Escopo | None, depois: Escopo | None
) -> None:
    """Avisa que um dado do calendário mudou e a visão precisa ser regerada.

    Args:
        antes: Calendário afetado antes da mudança.
        depois: Calendário afetado depois da mudança.

    Raises:
        ValueError: Se os dois escopos forem nulos.
    """
    if antes is None and depois is None:
        raise ValueError("Informe ao menos um escopo.")
    escopos = [escopo for escopo in (antes, depois) if escopo is not None]
    transaction.on_commit(lambda: _regerar(escopos), robust=True)
