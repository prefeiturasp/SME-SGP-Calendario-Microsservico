"""Regras de negócio do app eventos.

Orquestra os repositórios. Não importa do DRF nem do HTTP do Django.
"""

from calendar import monthrange
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction

from apps.abrangencia.conferencia import AbrangenciaEventos
from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_FORA_DA_ABRANGENCIA,
    PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    LETIVO_INFORMATIVOS,
    PAGINA_PADRAO_PAGINACAO,
    PERFIL_PAAI,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
    CodigoTipoEvento,
    StatusEvento,
    TipoData,
    TipoFeriado,
)
from apps.core.excecoes import ErroDominio
from apps.core.repository import RespostaPaginada
from apps.eventos.constants import (
    MENSAGEM_EVENTO_ALTERADO,
    MENSAGEM_EVENTO_CADASTRADO,
    NOME_TODAS,
    PERFIS_GESTAO_QUE_VEEM_PENDENTES,
    PERFIS_QUE_VEEM_ITINERANCIA_PAAI,
    TIPO_ESCOLA_NAO_INFORMADO,
    PadraoRecorrencia,
    PadraoRecorrenciaMensal,
)
from apps.eventos.erros import MENSAGENS_ERRO_EVENTO, CodigoErroEvento
from apps.eventos.recorrencia import RegraRecorrencia, gerar_datas
from apps.eventos.repository import (
    FiltroEventosDoPeriodo,
    FiltroListagemTipoEvento,
    ItemTipoEvento,
    RepositorioEvento,
    RepositorioTipoEvento,
)
from apps.eventos.validators import ValidadorEvento, ValidadorTipoEvento
from apps.institucional.contratos import DreInstitucional, UeInstitucional
from apps.institucional.services import ServicoInstitucional
from apps.motor_dias_letivos.constants import CodigoViolacao
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Calendario,
    Escopo,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Evento as EventoDominio,
)
from apps.motor_dias_letivos.dominio.validacao_eventos import (
    exige_aprovacao,
    letivo_coerente_com_tipo,
    tipo_feriado_valido,
    validar_evento,
)
from apps.motor_dias_letivos.repository import montar_calendario
from apps.motor_dias_letivos.services import registrar_mudanca_no_calendario


def _erro(
    codigo: CodigoErroEvento, detalhes: Sequence[object] | None = None
) -> ErroDominio:
    """Cria o erro de domínio com a mensagem padrão do código.

    Args:
        codigo: Código do erro.
        detalhes: Violações ou outros detalhes do erro.

    Returns:
        Erro pronto para ser levantado.
    """
    return ErroDominio(codigo.value, MENSAGENS_ERRO_EVENTO[codigo], detalhes)


def _resultado(mensagem: str) -> list[dict[str, object]]:
    """Monta a resposta de uma escrita bem-sucedida.

    Args:
        mensagem: Texto mostrado ao usuário.

    Returns:
        Lista com o resultado da operação.
    """
    return [{"mensagem": mensagem, "sucesso": True}]


def _vazio_para_nulo(valor: Any) -> Any:
    """Troca texto vazio por nulo.

    Args:
        valor: Valor recebido na requisição.

    Returns:
        O valor, ou nulo quando é vazio.
    """
    return valor or None


def _motivo(erro: ErroDominio) -> str:
    """Resume por que o evento foi recusado.

    Args:
        erro: Erro levantado na validação do evento.

    Returns:
        Mensagens das violações, quando há, ou a mensagem do erro.
    """
    mensagens = dict.fromkeys(
        str(getattr(detalhe, "mensagem", detalhe)) for detalhe in erro.detalhes
    )
    return " ".join(mensagens) or erro.mensagem


def _data_recusada(data: date, erro: ErroDominio) -> dict[str, object]:
    """Retorno para uma data recusada da série.

    Args:
        data: Data do evento recusado.
        erro: Erro que recusou o evento.

    Returns:
        Linha com a data, o motivo e ``sucesso`` falso.
    """
    return {"mensagem": f"{data:%d/%m/%Y} - {_motivo(erro)}", "sucesso": False}


def _sem_o_evento(calendario: Calendario, evento_id: int) -> Calendario:
    """Retira do calendário a versão gravada do evento em alteração.

    Assim o evento não é validado contra si mesmo.

    Args:
        calendario: Calendário montado para a validação.
        evento_id: Evento sendo alterado.

    Returns:
        Cópia do calendário, sem esse evento.
    """
    return Calendario(
        tipo=calendario.tipo,
        ue_codigo=calendario.ue_codigo,
        bimestres=calendario.bimestres,
        eventos=tuple(e for e in calendario.eventos if e.id != evento_id),
        feriados_fixos=calendario.feriados_fixos,
    )


def _dre_e_ue(dados: Mapping[str, Any]) -> tuple[str | None, str | None]:
    """Obtém a DRE e a UE de um evento.

    Args:
        dados: Evento ou campos do evento.

    Returns:
        Códigos da DRE e da UE; nulos quando o evento não é delas.
    """
    return dados.get("dre_id") or None, dados.get("ue_id") or None


def _escopo(dados: Mapping[str, Any]) -> Escopo:
    """Indica o calendário afetado pelo evento.

    Args:
        dados: Evento ou campos do evento.

    Returns:
        Calendário da UE do evento, ou da SME quando não há UE.
    """
    return Escopo(dados["tipo_calendario_id"], dados.get("ue_id") or None)


def _ve_pendentes(
    perfil: UUID | None, abrangencia: AbrangenciaVigente
) -> bool:
    """Indica se o perfil vê os eventos aguardando aprovação no mês.

    Args:
        perfil: Perfil selecionado do usuário.
        abrangencia: Nível de acesso do perfil.

    Returns:
        True para perfil de nível SME ou DRE, ou da gestão da UE.
    """
    return (
        abrangencia.nivel != TipoNivelAcesso.UE
        or perfil in PERFIS_GESTAO_QUE_VEEM_PENDENTES
    )


def _filtro_do_periodo(
    tipo_calendario_id: int,
    inicio: date,
    fim: date,
    filtro: Mapping[str, Any],
    usuario: UsuarioAuditoria,
    abrangencia: AbrangenciaVigente,
) -> FiltroEventosDoPeriodo:
    """Monta a consulta de eventos com o que o perfil do usuário vê.

    Perfil de UE só vê tipos com local DRE se for da gestão da UE. O PAAI
    só vê a Itinerância PAAI, que fica restrita a alguns perfis.

    Args:
        tipo_calendario_id: Calendário dos eventos.
        inicio: Primeiro dia do período.
        fim: Último dia do período.
        filtro: DRE, UE e se mostra os eventos da SME.
        usuario: Usuário da requisição.
        abrangencia: Nível de acesso do perfil.

    Returns:
        Critérios da consulta, sem os pendentes do perfil.
    """
    perfil = usuario.perfil
    return FiltroEventosDoPeriodo(
        tipo_calendario_id=tipo_calendario_id,
        inicio=inicio,
        fim=fim,
        dre_codigo=filtro["dre_codigo"],
        ue_codigo=filtro["ue_codigo"],
        evento_sme=filtro["evento_sme"],
        criador_rf=usuario.rf,
        esconde_local_dre=(
            abrangencia.nivel == TipoNivelAcesso.UE
            and perfil not in PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE
        ),
        so_itinerancia_paai=perfil == PERFIL_PAAI,
        esconde_itinerancia_paai=(
            perfil not in PERFIS_QUE_VEEM_ITINERANCIA_PAAI
        ),
    )


def _dias_no_periodo(
    evento: Mapping[str, Any], inicio: date, fim: date
) -> Iterator[date]:
    """Percorre os dias do evento dentro do período.

    Evento sem data de fim vale só para a data de início.

    Args:
        evento: Evento com data de início e de fim.
        inicio: Primeiro dia do período.
        fim: Último dia do período.

    Yields:
        Cada dia do evento que cai no período.
    """
    dia = max(evento["data_inicio"], inicio)
    ultimo = min(evento["data_fim"] or evento["data_inicio"], fim)
    while dia <= ultimo:
        yield dia
        dia += timedelta(days=1)


def _com_nomes_de_dre_e_ue(
    evento: Mapping[str, Any],
    dres: Mapping[str, DreInstitucional],
    ues: Mapping[str, UeInstitucional],
) -> dict[str, object]:
    """Monta o evento do dia com os nomes da DRE e da UE.

    Evento da SME vale para todas as DREs e UEs, e o da DRE para todas as
    UEs dela. Evento sem fim gravado termina no dia em que começa
    como no legado.

    Args:
        evento: Evento como sai da consulta por período.
        dres: DREs do Institucional, pelo código.
        ues: UEs do Institucional, pelo código.

    Returns:
        Evento com sigla da DRE, nome e tipo da UE e datas com hora.
    """
    dre_nome: str | None = NOME_TODAS
    ue_nome: str | None = NOME_TODAS
    ue_tipo: int | None = TIPO_ESCOLA_NAO_INFORMADO
    if evento["ue_id"]:
        ue = ues.get(evento["ue_id"])
        dre_nome = ue["dre_sigla"] if ue else None
        ue_nome = _nome_da_ue_com_tipo(ue) if ue else None
        ue_tipo = ue["codigo_tipo_escola"] if ue else None
    elif evento["dre_id"]:
        dre = dres.get(evento["dre_id"])
        dre_nome = dre["sigla"] if dre else None
    data_inicio = evento["data_inicio"]
    return {
        "codigo_uuid": evento["codigo_uuid"],
        "nome": evento["nome"],
        "tipo_evento": evento["tipo_evento"],
        "dre_nome": dre_nome,
        "ue_tipo": ue_tipo,
        "ue_nome": ue_nome,
        "descricao": evento["descricao"],
        "data_inicio": datetime.combine(data_inicio, time.min),
        "data_fim": datetime.combine(
            evento["data_fim"] or data_inicio, time.min
        ),
    }


def _nome_da_ue_com_tipo(ue: UeInstitucional) -> str:
    """Retorna o nome da UE com a sigla do tipo na frente."""
    if ue["codigo_tipo_escola"] == TIPO_ESCOLA_NAO_INFORMADO:
        return ue["nome"]
    return f"{ue['sigla_tipo_escola']} {ue['nome']}"


class ServicoEvento:
    """Define os casos de uso do cadastro de eventos."""

    def __init__(
        self,
        repositorio: RepositorioEvento | None = None,
        repositorio_tipo: RepositorioTipoEvento | None = None,
        servico_institucional: ServicoInstitucional | None = None,
        abrangencia: AbrangenciaEventos | None = None,
    ) -> None:
        """Configura os repositórios usados pelo serviço.

        Args:
            repositorio: Persistência de eventos.
            repositorio_tipo: Persistência de tipos de evento.
            servico_institucional: Consulta dos nomes de DRE e UE.
            abrangencia: Regras de abrangência do usuário. Sem elas, a
                lista, o detalhe e as escritas são recusados.
        """
        self._repositorio = repositorio or RepositorioEvento()
        self._repositorio_tipo = repositorio_tipo or RepositorioTipoEvento()
        self._servico_institucional = (
            servico_institucional or ServicoInstitucional()
        )
        self._abrangencia = abrangencia
        self._calendarios: dict[int, dict[str, Any]] = {}

    def listar(self, filtro: Mapping[str, Any]) -> RespostaPaginada:
        """Lista uma página de eventos de um calendário.

        Args:
            filtro: Critérios da busca, com a paginação. O calendário vem
                pela chave interna ou pelo código UUID. A página começa
                em 1; sem página vale a primeira, sem tamanho vale o
                padrão, e o tamanho nunca passa do máximo.

        Returns:
            Itens da página, cada um com o indicador do que o usuário pode
            fazer, e metadados da paginação, com a página contada a partir
            de 1.

        Raises:
            ErroDominio: Quando o calendário informado não existe ou o
                filtro está fora da abrangência do usuário.
        """
        abrangencia = self._exigir_abrangencia()
        criterios = self._com_ids_internos(filtro)
        pagina = criterios.pop("pagina_atual", None) or PAGINA_PADRAO_PAGINACAO
        tamanho = criterios.pop("tamanho_pagina", None)
        tamanho = min(
            tamanho or QUANTIDADE_REGISTROS_PADRAO, QUANTIDADE_REGISTROS_MAXIMO
        )
        calendario = self._dados_do_calendario(criterios["tipo_calendario_id"])
        abrangencia.conferir_filtro(
            calendario,
            criterios.get("dre_id") or None,
            criterios.get("ue_id") or None,
        )
        criterios["inclui_eventos_da_dre"] = abrangencia.ve_eventos_da_dre
        resposta = self._repositorio.listar_filtrado(
            criterios, pagina - 1, tamanho
        )
        itens = cast(list[dict[str, object]], resposta["itens"])
        self._adicionar_descricoes_institucionais(itens)
        for item in itens:
            item["pode_alterar_excluir_por_perfil_abrangencia"] = (
                abrangencia.pode_escrever(calendario, *_dre_e_ue(item))
            )
        return {**resposta, "itens": itens, "pagina_atual": pagina}

    def _adicionar_descricoes_institucionais(
        self, itens: list[dict[str, object]]
    ) -> None:
        """Adiciona em lote os nomes das UEs e DREs aos eventos."""
        codigos_dre = sorted(
            {str(item["dre_id"]) for item in itens if item.get("dre_id")}
        )
        codigos_ue = sorted(
            {str(item["ue_id"]) for item in itens if item.get("ue_id")}
        )
        dres = (
            self._servico_institucional.consultar_dres(codigos_dre)
            if codigos_dre
            else {}
        )
        ues = (
            self._servico_institucional.consultar_ues(codigos_ue)
            if codigos_ue
            else {}
        )
        for item in itens:
            dre = dres.get(str(item.get("dre_id") or ""))
            ue = ues.get(str(item.get("ue_id") or ""))
            descricao = None
            if ue:
                descricao = ue["nome"]
            elif dre:
                descricao = dre["nome"]
            item["descricao_dre_ue"] = descricao

    def obter(self, codigo_uuid: UUID) -> dict[str, object]:
        """Obtém um evento com os bimestres vinculados.

        Args:
            codigo_uuid: Código UUID do evento.

        Returns:
            Dados do evento, com o que o usuário pode fazer com ele.

        Raises:
            ErroDominio: Quando o evento não existe ou está fora da
                abrangência do usuário.
        """
        abrangencia = self._exigir_abrangencia()
        try:
            evento = self._repositorio.obter_detalhe(codigo_uuid)
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.EVENTO_NAO_ENCONTRADO) from None
        calendario = self._dados_do_calendario(
            cast(int, evento["tipo_calendario_id"])
        )
        dre, ue = _dre_e_ue(evento)
        abrangencia.conferir_visao(calendario, dre, ue)
        letivo = str(evento.get("letivo") or "")
        return {
            **evento,
            "letivo": int(letivo) if letivo.isdigit() else None,
            "pode_alterar": self._pode_alterar(evento),
            "pode_excluir": not self._eh_feriado(evento),
            "pode_alterar_excluir_por_perfil_abrangencia": (
                abrangencia.pode_escrever(calendario, dre, ue)
            ),
            "recorrencia_eventos": None,
        }

    def listar_tipos_do_mes(
        self,
        filtro: Mapping[str, Any],
        usuario: UsuarioAuditoria,
        abrangencia: AbrangenciaVigente = ABRANGENCIA_SME,
    ) -> list[dict[str, object]]:
        """Lista os tipos de evento de cada dia do mês.

        Um evento entra em todos os seus dias dentro do mês.

        Args:
            filtro: Mês, código UUID do calendário, DRE, UE e se mostra os
                eventos da SME.
            usuario: Usuário da requisição, que vê também os próprios
                eventos pendentes.
            abrangencia: DREs e UEs que o usuário vê.

        Returns:
            Dias com evento, em ordem crescente, com os tipos sem repetição.

        Raises:
            ErroDominio: Quando o calendário não existe ou a DRE ou a UE
                está fora da abrangência.
        """
        abrangencia.conferir_visao(filtro["dre_codigo"], filtro["ue_codigo"])
        tipo_calendario_id, ano = self._id_e_ano_do_calendario(
            filtro["tipo_calendario_uuid"]
        )
        mes = filtro["mes"]
        inicio = date(ano, mes, 1)
        fim = date(ano, mes, monthrange(ano, mes)[1])
        criterios = replace(
            _filtro_do_periodo(
                tipo_calendario_id, inicio, fim, filtro, usuario, abrangencia
            ),
            inclui_pendentes=_ve_pendentes(usuario.perfil, abrangencia),
        )
        tipos_por_dia: dict[int, dict[str, None]] = {}
        for evento in self._repositorio.listar_do_periodo(criterios):
            for dia in _dias_no_periodo(evento, inicio, fim):
                tipos_por_dia.setdefault(dia.day, {})[
                    evento["tipo_evento"]
                ] = None
        return [
            {"dia": dia, "tipos_evento": list(tipos)}
            for dia, tipos in sorted(tipos_por_dia.items())
        ]

    def listar_eventos_do_dia(
        self,
        filtro: Mapping[str, Any],
        usuario: UsuarioAuditoria,
        abrangencia: AbrangenciaVigente = ABRANGENCIA_SME,
    ) -> list[dict[str, object]]:
        """Lista os eventos de um dia, com os nomes da DRE e da UE.

        Args:
            filtro: Mês, dia, código UUID do calendário, DRE, UE e se mostra
                os eventos da SME.
            usuario: Usuário da requisição, que vê também os próprios
                eventos pendentes.
            abrangencia: DREs e UEs que o usuário vê.

        Returns:
            Eventos que cobrem o dia no ano letivo do calendário.

        Raises:
            ErroDominio: Quando o calendário não existe, a data não existe
                no ano dele, a DRE ou a UE está fora da abrangência ou o
                Institucional não responde.
        """
        abrangencia.conferir_visao(filtro["dre_codigo"], filtro["ue_codigo"])
        tipo_calendario_id, ano = self._id_e_ano_do_calendario(
            filtro["tipo_calendario_uuid"]
        )
        try:
            data = date(ano, filtro["mes"], filtro["dia"])
        except ValueError:
            raise _erro(CodigoErroEvento.DATA_INVALIDA) from None
        eventos = self._repositorio.listar_do_periodo(
            _filtro_do_periodo(
                tipo_calendario_id, data, data, filtro, usuario, abrangencia
            )
        )
        ues = self._servico_institucional.consultar_ues(
            sorted({evento["ue_id"] for evento in eventos if evento["ue_id"]})
        )
        dres = self._servico_institucional.consultar_dres(
            sorted(
                {
                    evento["dre_id"]
                    for evento in eventos
                    if evento["dre_id"] and not evento["ue_id"]
                }
            )
        )
        return [
            _com_nomes_de_dre_e_ue(evento, dres, ues) for evento in eventos
        ]

    def criar(
        self,
        dados: Mapping[str, Any],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> list[dict[str, object]]:
        """Cadastra um evento depois de validá-lo.

        Args:
            dados: Dados do evento recebidos na requisição.
            usuario: Usuário responsável; sem usuário, vale o sistema.

        Returns:
            Resultado da operação. Com repetição, traz ainda o total de
            eventos criados na série e uma linha para cada data recusada;
            com cópia, uma linha para cada calendário de destino.

        Raises:
            ErroDominio: Quando o evento viola alguma regra, está fora da
                abrangência do usuário, precisa de confirmação de data,
                tem uma repetição inválida ou gera mais datas que o limite.
        """
        self._exigir_abrangencia()
        dados = self._com_ids_internos(dados)
        with transaction.atomic():
            if self._eh_feriado(dados):
                self._conferir_escrita(
                    cast(int, dados["tipo_calendario_id"]), None, None
                )
            campos, status = self._preparar(dados, None)
            self._conferir_escrita(
                campos["tipo_calendario_id"], *_dre_e_ue(campos)
            )
            self._conferir_ue_da_dre(campos)
            regra = self._regra_recorrencia(dados, campos)
            datas = [] if regra is None else gerar_datas(regra)
            evento = self._gravar(campos, status, usuario)
            resultado = _resultado(MENSAGEM_EVENTO_CADASTRADO)
            if regra is not None:
                resultado += self._criar_serie(
                    dados, campos, datas, evento["id"], usuario
                )
            registrar_mudanca_no_calendario(None, _escopo(campos))
        return resultado + self._copiar(dados, usuario)

    def alterar(
        self,
        codigo_uuid: UUID,
        dados: Mapping[str, Any],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> list[dict[str, object]]:
        """Altera um evento depois de validá-lo.

        Args:
            codigo_uuid: Código UUID do evento.
            dados: Novos dados do evento.
            usuario: Usuário responsável; sem usuário, vale o sistema.

        Returns:
            Resultado da operação; com a série completa, traz ainda o total
            de eventos seguintes que receberam a alteração; com cópia, uma
            linha para cada calendário de destino.

        Raises:
            ErroDominio: Quando o evento não existe, não pode ser alterado,
                está fora da abrangência do usuário, viola alguma regra ou
                precisa de confirmação de data.
        """
        self._exigir_abrangencia()
        dados = self._com_ids_internos(dados)
        with transaction.atomic():
            atual = self._obter_ativo(codigo_uuid)
            evento_id = cast(int, atual["id"])
            self._conferir_escrita(
                cast(int, atual["tipo_calendario_id"]), *_dre_e_ue(atual)
            )
            self._conferir_alteravel(atual)
            campos, status = self._preparar(dados, evento_id)
            self._conferir_escrita(
                campos["tipo_calendario_id"], *_dre_e_ue(campos)
            )
            self._conferir_ue_da_dre(campos)
            self._repositorio.atualizar(
                evento_id,
                {**campos, "status": status},
                usuario,
            )
            resultado = _resultado(MENSAGEM_EVENTO_ALTERADO)
            if dados.get("alterar_a_recorrencia_completa") and atual.get(
                "evento_pai_id"
            ):
                resultado += self._alterar_serie(
                    dados,
                    evento_id,
                    cast(int, atual["evento_pai_id"]),
                    campos,
                    usuario,
                )
            registrar_mudanca_no_calendario(_escopo(atual), _escopo(campos))
        return resultado + self._copiar(dados, usuario)

    def excluir(
        self,
        codigos_uuid: Sequence[UUID],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente eventos.

        A exclusão não confere se outros eventos dependem dos excluídos.

        Args:
            codigos_uuid: Códigos UUID dos eventos.
            usuario: Usuário responsável; sem usuário, vale o sistema.

        Returns:
            Quantidade de eventos excluídos.

        Raises:
            ErroDominio: Quando nenhum dos eventos existe ou algum deles
                é feriado ou está fora da abrangência do usuário. Nesses
                casos, nenhum evento é excluído.
        """
        self._exigir_abrangencia()
        with transaction.atomic():
            eventos = self._repositorio.listar_por_uuids(
                codigos_uuid, bloquear=True
            )
            if not eventos:
                raise _erro(CodigoErroEvento.EVENTO_NAO_ENCONTRADO)
            for evento in eventos:
                self._conferir_escrita(
                    cast(int, evento["tipo_calendario_id"]),
                    *_dre_e_ue(evento),
                )
                if self._eh_feriado(evento):
                    raise _erro(CodigoErroEvento.FERIADO_NAO_PODE_SER_EXCLUIDO)
            quantidade = self._repositorio.excluir(
                [evento["id"] for evento in eventos],
                usuario,
            )
            for escopo in dict.fromkeys(_escopo(e) for e in eventos):
                registrar_mudanca_no_calendario(escopo, None)
        return quantidade

    def _exigir_abrangencia(self) -> AbrangenciaEventos:
        """Devolve as regras de abrangência do usuário.

        Returns:
            Regras de abrangência de eventos configuradas no serviço.

        Raises:
            ErroDominio: Quando o serviço foi criado sem elas.
        """
        if self._abrangencia is None:
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_FORA_DA_ABRANGENCIA
            )
        return self._abrangencia

    def _dados_do_calendario(self, tipo_calendario_id: int) -> dict[str, Any]:
        """Obtém ano letivo e modalidade do calendário, uma vez por pedido.

        Args:
            tipo_calendario_id: Calendário consultado.

        Returns:
            Dados usados na conferência de abrangência.

        Raises:
            ErroDominio: Quando o calendário não existe ou foi excluído.
        """
        if tipo_calendario_id not in self._calendarios:
            try:
                self._calendarios[tipo_calendario_id] = (
                    self._repositorio.obter_calendario(tipo_calendario_id)
                )
            except ObjectDoesNotExist:
                raise _erro(
                    CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO
                ) from None
        return self._calendarios[tipo_calendario_id]

    def _conferir_escrita(
        self, tipo_calendario_id: int, dre: str | None, ue: str | None
    ) -> None:
        """Garante que o usuário grava no calendário, na DRE e na UE.

        Args:
            tipo_calendario_id: Calendário do evento.
            dre: DRE do evento, ou nula para toda a rede.
            ue: UE do evento, ou nula.

        Raises:
            ErroDominio: Quando está fora da abrangência.
        """
        self._exigir_abrangencia().conferir_escrita(
            self._dados_do_calendario(tipo_calendario_id), dre, ue
        )

    def _conferir_ue_da_dre(self, campos: Mapping[str, Any]) -> None:
        """Garante que a UE do evento pertence à DRE.

        Args:
            campos: Campos do evento a gravar.

        Raises:
            ErroDominio: Quando a UE não é da DRE ou o Institucional não
                responde.
        """
        dre, ue = _dre_e_ue(campos)
        if ue and not self._servico_institucional.validar_ue_da_dre(
            ue, cast(str, dre)
        ):
            raise _erro(CodigoErroEvento.UE_FORA_DA_DRE)

    def _com_ids_internos(self, dados: Mapping[str, Any]) -> dict[str, Any]:
        """Troca os códigos UUID de calendário e feriado pelas chaves internas.

        Args:
            dados: Dados recebidos na requisição.

        Returns:
            Cópia dos dados com ``tipo_calendario_id`` e ``feriado_id``
            preenchidos quando vieram os códigos UUID. Os calendários de
            cópia são convertidos ao copiar, para que um destino
            inexistente não impeça os demais.

        Raises:
            ErroDominio: Quando o calendário ou o feriado informado não
                existe.
        """
        convertidos = dict(dados)
        calendario = convertidos.pop("tipo_calendario_uuid", None)
        if calendario is not None:
            convertidos["tipo_calendario_id"] = self._id_do_calendario(
                calendario
            )
        feriado = convertidos.pop("feriado_uuid", None)
        if feriado is not None:
            try:
                convertidos["feriado_id"] = self._repositorio.id_do_feriado(
                    feriado
                )
            except ObjectDoesNotExist:
                raise _erro(CodigoErroEvento.FERIADO_NAO_ENCONTRADO) from None
        return convertidos

    def _id_do_calendario(self, codigo_uuid: UUID) -> int:
        """Obtém a chave interna do calendário.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.

        Returns:
            Identificador do tipo de calendário.

        Raises:
            ErroDominio: Quando o calendário não existe ou foi excluído.
        """
        try:
            return self._repositorio.id_do_calendario(codigo_uuid)
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO) from None

    def _id_e_ano_do_calendario(self, codigo_uuid: UUID) -> tuple[int, int]:
        """Obtém a chave interna e o ano letivo do calendário.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.

        Returns:
            Identificador e ano letivo do tipo de calendário.

        Raises:
            ErroDominio: Quando o calendário não existe ou foi excluído.
        """
        try:
            return self._repositorio.id_e_ano_do_calendario(codigo_uuid)
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO) from None

    def _conferir_alteravel(self, atual: Mapping[str, Any]) -> None:
        """Confere se o evento pode ser alterado.

        Args:
            atual: Evento como está gravado.

        Raises:
            ErroDominio: Quando o evento está em aprovação, o tipo dele é
                somente leitura, ele foi criado pelo fechamento ou
                ele foi gerado pelo sistema.
        """
        if not self._pode_alterar(atual):
            raise _erro(CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO)

    def _pode_alterar(self, atual: Mapping[str, Any]) -> bool:
        """Indica se o evento pode ser alterado.

        Args:
            atual: Evento como está gravado.

        Returns:
            Falso quando o evento está em aprovação, o tipo dele é somente
            leitura, ele foi criado pelo fechamento ou foi gerado pelo
            sistema.
        """
        tipo = self._buscar_tipo(atual.get("tipo_evento_id"))
        somente_leitura = bool(tipo and tipo.get("somente_leitura"))
        em_aprovacao = atual.get("status") == StatusEvento.AGUARDANDO_APROVACAO
        gerado_pelo_sistema = atual.get("criado_rf") == SISTEMA.rf
        originado_por_fechamento = bool(
            atual.get("originado_por_fechamento")
            or self._repositorio.originado_por_fechamento(
                cast(int, atual["id"])
            )
        )
        return not (
            somente_leitura
            or em_aprovacao
            or originado_por_fechamento
            or gerado_pelo_sistema
        )

    def _eh_feriado(
        self,
        evento: Mapping[str, Any],
        tipo: Mapping[str, Any] | None = None,
    ) -> bool:
        """Reconhece feriados pelo vínculo ou pelo código do tipo.

        Args:
            evento: Campos do evento com as chaves internas.
            tipo: Tipo já consultado; sem ele, busca pelo tipo do evento.

        Returns:
            Se há vínculo de feriado ou o tipo tem código Feriado.

        Raises:
            ErroDominio: Quando o tipo de evento informado não existe.
        """
        if evento.get("feriado_id") is not None:
            return True
        tipo = tipo or self._buscar_tipo(evento.get("tipo_evento_id"))
        return bool(tipo and tipo.get("codigo") == CodigoTipoEvento.FERIADO)

    def _alterar_serie(
        self,
        dados: Mapping[str, Any],
        evento_id: int,
        evento_pai_id: int,
        campos: Mapping[str, Any],
        usuario: UsuarioAuditoria,
    ) -> list[dict[str, object]]:
        """Repassa a alteração aos eventos seguintes da série.

        Cada evento seguinte mantém as próprias datas e é validado como
        uma alteração comum; se for recusado, fica como estava sem impedir
        os demais. Evento de feriado, em aprovação, somente leitura,
        gerado pelo sistema ou criado pelo fechamento nunca é alterado
        pela série.

        Args:
            dados: Dados do evento recebidos na requisição.
            evento_id: Evento alterado.
            evento_pai_id: Primeiro evento da série.
            campos: Campos do evento já alterado.
            usuario: Usuário que está alterando.

        Returns:
            Total de eventos da série alterados e uma linha para cada
            evento recusado, com a data e o motivo.
        """
        calendario = self._calendario(campos, evento_id)
        seguintes = self._repositorio.listar_ids_da_serie(
            evento_pai_id, evento_id, campos["data_inicio"]
        )
        alterados = 0
        recusadas: list[dict[str, object]] = []
        for identificador in seguintes:
            atual = self._repositorio.obter_por_id(identificador)
            inicio = cast(date, atual["data_inicio"])
            ocorrencia = {
                **dados,
                "data_inicio": inicio,
                "data_fim": atual["data_fim"] or inicio,
                "data_confirmada": False,
            }
            try:
                with transaction.atomic():
                    if self._eh_feriado(atual):
                        raise _erro(
                            CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
                        )
                    self._conferir_escrita(
                        cast(int, atual["tipo_calendario_id"]),
                        *_dre_e_ue(atual),
                    )
                    self._conferir_alteravel(atual)
                    campos_data, status = self._preparar(
                        ocorrencia,
                        identificador,
                        _sem_o_evento(calendario, identificador),
                    )
                    self._repositorio.atualizar(
                        identificador,
                        {**campos_data, "status": status},
                        usuario,
                    )
                alterados += 1
            except ErroDominio as erro:
                recusadas.append(_data_recusada(inicio, erro))
        return [
            {
                "mensagem": f"{alterados} evento(s) da série alterado(s).",
                "sucesso": True,
            },
            *recusadas,
        ]

    def _gravar(
        self,
        campos: Mapping[str, Any],
        status: int,
        usuario: UsuarioAuditoria,
        evento_pai_id: int | None = None,
    ) -> dict[str, Any]:
        """Grava um evento novo.

        Args:
            campos: Campos do evento.
            status: Situação do evento.
            usuario: Usuário que está cadastrando.
            evento_pai_id: Primeiro evento da série, quando há.

        Returns:
            Evento gravado.
        """
        return self._repositorio.inserir(
            {
                **campos,
                "status": status,
                "evento_pai_id": evento_pai_id,
                "migrado": False,
                "codigo_uuid": uuid4(),
            },
            usuario,
        )

    def _regra_recorrencia(
        self, dados: Mapping[str, Any], campos: Mapping[str, Any]
    ) -> RegraRecorrencia | None:
        """Monta a regra de repetição pedida para o evento.

        Args:
            dados: Dados do evento recebidos na requisição.
            campos: Campos do evento a gravar.

        Returns:
            Regra de repetição, ou nada quando o evento não se repete.
            Sem data final, vale o fim do último bimestre do calendário.

        Raises:
            ErroDominio: Quando o evento não é de data única ou o
                calendário não tem bimestres para limitar a repetição.
        """
        pedido = dados.get("recorrencia_eventos")
        if not pedido:
            return None
        if campos["data_inicio"] != campos["data_fim"]:
            raise ErroDominio(
                CodigoErroEvento.RECORRENCIA_INVALIDA.value,
                "A recorrência só é permitida para evento de data única.",
            )
        fim = pedido.get("data_fim")
        if fim is None:
            bimestres = self._calendario(campos, None).bimestres
            if not bimestres:
                raise ErroDominio(
                    CodigoErroEvento.RECORRENCIA_INVALIDA.value,
                    "O calendário não tem período escolar para limitar a "
                    "recorrência.",
                )
            fim = max(bimestre.fim for bimestre in bimestres)
        mensal = pedido.get("padrao_recorrencia_mensal")
        return RegraRecorrencia(
            padrao=PadraoRecorrencia(pedido["padrao"]),
            data_inicio=pedido["data_inicio"],
            data_fim=fim,
            repete_a_cada=pedido["repete_a_cada"],
            dias_da_semana=tuple(pedido["dias_da_semana"]),
            padrao_mensal=(
                None if mensal is None else PadraoRecorrenciaMensal(mensal)
            ),
            dia_de_ocorrencia=pedido.get("dia_de_ocorrencia"),
        )

    def _criar_serie(
        self,
        dados: Mapping[str, Any],
        campos: Mapping[str, Any],
        datas: Sequence[date],
        evento_pai_id: int,
        usuario: UsuarioAuditoria,
    ) -> list[dict[str, object]]:
        """Cria os eventos que repetem o primeiro.

        Cada data é validada como um cadastro comum e, se recusada, é
        pulada sem impedir as demais. A data do próprio evento original
        não gera um novo evento.

        Args:
            dados: Dados do evento recebidos na requisição.
            campos: Campos do evento original.
            datas: Datas em que o evento se repete.
            evento_pai_id: Evento original da série.
            usuario: Usuário que está cadastrando.

        Returns:
            Total de eventos criados e uma linha para cada data recusada.

        """
        calendario = self._calendario(campos, None)
        criados = 0
        recusadas: list[dict[str, object]] = []
        for data in datas:
            if data == campos["data_inicio"]:
                continue
            ocorrencia = {
                **dados,
                "data_inicio": data,
                "data_fim": data,
                "data_confirmada": False,
            }
            try:
                with transaction.atomic():
                    campos_data, status = self._preparar(
                        ocorrencia, None, calendario
                    )
                    self._gravar(campos_data, status, usuario, evento_pai_id)
                criados += 1
            except ErroDominio as erro:
                recusadas.append(_data_recusada(data, erro))
        return [
            {
                "mensagem": (
                    f"{criados} evento(s) recorrente(s) cadastrado(s)."
                ),
                "sucesso": True,
            },
            *recusadas,
        ]

    def _copiar(
        self, dados: Mapping[str, Any], usuario: UsuarioAuditoria
    ) -> list[dict[str, object]]:
        """Cadastra o evento nos outros calendários pedidos.

        Cada destino é validado contra o próprio calendário; a recusa de um
        não impede os demais.

        Args:
            dados: Dados do evento recebidos na requisição.
            usuario: Usuário que está cadastrando.

        Returns:
            Uma linha para cada calendário de destino.
        """
        resultado: list[dict[str, object]] = []
        for destino in dados.get("tipos_calendario_para_copiar") or []:
            nome = destino.get("nome_calendario", "")
            try:
                copia = {
                    **dados,
                    "tipo_calendario_id": self._destino_da_copia(destino),
                    "data_confirmada": False,
                }
                with transaction.atomic():
                    campos, status = self._preparar(copia, None)
                    self._conferir_escrita(
                        campos["tipo_calendario_id"], *_dre_e_ue(campos)
                    )
                    self._gravar(campos, status, usuario)
                    registrar_mudanca_no_calendario(None, _escopo(campos))
            except ErroDominio as erro:
                resultado.append(
                    {
                        "mensagem": (
                            f"Erro ao copiar para o calendário '{nome}'. "
                            f"{_motivo(erro)}"
                        ),
                        "sucesso": False,
                    }
                )
            else:
                resultado.append(
                    {
                        "mensagem": (
                            f"Evento copiado para o calendário '{nome}'."
                        ),
                        "sucesso": True,
                    }
                )
        return resultado

    def _destino_da_copia(self, destino: Mapping[str, Any]) -> int:
        """Obtém a chave interna do calendário que recebe a cópia.

        Args:
            destino: Calendário de destino, pela chave interna ou pelo
                código UUID.

        Returns:
            Identificador do tipo de calendário.

        Raises:
            ErroDominio: Quando o calendário não existe ou foi excluído.
        """
        codigo = destino.get("tipo_calendario_uuid")
        if codigo is not None:
            return self._id_do_calendario(codigo)
        return cast(int, destino["tipo_calendario_id"])

    def _obter_ativo(self, codigo_uuid: UUID) -> dict[str, object]:
        """Obtém o evento ativo ou falha.

        Args:
            codigo_uuid: Código UUID do evento.

        Returns:
            Dados do evento.

        Raises:
            ErroDominio: Quando o evento não existe.
        """
        try:
            return self._repositorio.obter_por_uuid(codigo_uuid, bloquear=True)
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.EVENTO_NAO_ENCONTRADO) from None

    def _buscar_tipo(self, tipo_evento_id: Any) -> dict[str, object] | None:
        """Carrega o tipo de evento informado.

        Args:
            tipo_evento_id: Identificador do tipo; pode estar vazio.

        Returns:
            Dados do tipo, ou nada quando o identificador não foi informado.

        Raises:
            ErroDominio: Quando o tipo não existe.
        """
        if tipo_evento_id in (None, ""):
            return None
        try:
            return self._repositorio_tipo.obter_por_id(tipo_evento_id)
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO) from None

    def _preparar(
        self,
        dados: Mapping[str, Any],
        evento_id: int | None,
        calendario: Calendario | None = None,
    ) -> tuple[dict[str, Any], int]:
        """Valida o evento e define o que será gravado.

        Args:
            dados: Dados do evento recebidos na requisição.
            evento_id: Evento sendo alterado; nulo no cadastro.
            calendario: Calendário já montado; sem ele, o serviço o monta.

        Returns:
            Campos do evento e o status que ele deve ter.

        Raises:
            ErroDominio: Quando o evento viola alguma regra ou precisa de
                confirmação de data.
        """
        tipo = self._buscar_tipo(dados.get("tipo_evento_id"))
        violacoes = ValidadorEvento().validar(dados, tipo)
        if violacoes:
            raise _erro(CodigoErroEvento.VALIDACAO, violacoes)
        if tipo is None:
            raise _erro(CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO)
        campos = self._campos(dados, tipo)
        evento = self._evento_do_motor(evento_id, campos, tipo)
        if calendario is None:
            calendario = self._calendario(campos, evento_id)
        if self._eh_feriado(campos, tipo):
            self._validar_feriado_manual(campos, tipo, calendario, evento_id)
        self._validar_no_motor(
            evento, calendario, bool(dados.get("data_confirmada"))
        )
        aprovacao = exige_aprovacao(evento, calendario)
        status = (
            StatusEvento.AGUARDANDO_APROVACAO
            if aprovacao
            else StatusEvento.APROVADO
        )
        return campos, int(status)

    def _validar_feriado_manual(
        self,
        campos: Mapping[str, Any],
        tipo: Mapping[str, Any],
        calendario: Calendario,
        evento_id: int | None = None,
    ) -> None:
        """Valida o feriado móvel do cadastro ou da alteração manual.

        Bloqueia o calendário antes de verificar se o feriado já possui
        evento. Deve ser chamado dentro de ``transaction.atomic``.

        Args:
            campos: Campos do evento com as chaves internas.
            tipo: Configuração do tipo de evento.
            calendario: Calendário usado para conferir o ano letivo.
            evento_id: Evento em alteração, que não conta como duplicado;
                nulo no cadastro.

        Raises:
            ErroDominio: Quando o feriado não está ativo, os dados não
                atendem às regras do cadastro manual ou já existe evento
                para esse feriado no calendário.
        """
        try:
            feriado = self._repositorio.obter_feriado_ativo(
                campos["feriado_id"]
            )
        except ObjectDoesNotExist:
            raise _erro(CodigoErroEvento.FERIADO_NAO_ENCONTRADO) from None
        data_catalogo = cast(date, feriado["data_feriado"])
        if (
            tipo.get("codigo") != CodigoTipoEvento.FERIADO
            or feriado["tipo"] != TipoFeriado.MOVEL
            or data_catalogo.year != calendario.tipo.ano_letivo
            or campos["data_inicio"].year != calendario.tipo.ano_letivo
            or campos["data_fim"].year != calendario.tipo.ano_letivo
            or campos["dre_id"] is not None
            or campos["ue_id"] is not None
            or not tipo_feriado_valido(
                tipo["local_ocorrencia"], tipo["letivo"]
            )
            or not letivo_coerente_com_tipo(
                tipo["letivo"], int(campos["letivo"])
            )
        ):
            raise _erro(CodigoErroEvento.FERIADO_MANUAL_INVALIDO)
        self._repositorio.bloquear_calendario(campos["tipo_calendario_id"])
        if self._repositorio.existe_para_calendario_e_feriado(
            campos["tipo_calendario_id"], campos["feriado_id"], evento_id
        ):
            raise _erro(CodigoErroEvento.FERIADO_JA_CADASTRADO)

    def _campos(
        self, dados: Mapping[str, Any], tipo: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Monta os campos do evento a partir da requisição e do tipo.

        Args:
            dados: Dados do evento recebidos na requisição.
            tipo: Tipo do evento.

        Returns:
            Campos prontos para gravar. A data final sempre é preenchida e,
            nos tipos de data única, é igual à inicial. Tipos informativos
            guardam o letivo do próprio tipo.
        """
        inicio: date = dados["data_inicio"]
        fim = dados.get("data_fim")
        if tipo["tipo_data"] == TipoData.UNICO or fim is None:
            fim = inicio
        letivo = tipo["letivo"]
        if letivo not in LETIVO_INFORMATIVOS:
            informado = dados.get("letivo")
            letivo = letivo if informado is None else int(informado)
        return {
            "nome": dados["nome"],
            "descricao": _vazio_para_nulo(dados.get("descricao")),
            "data_inicio": inicio,
            "data_fim": fim,
            "letivo": str(letivo),
            "feriado_id": _vazio_para_nulo(dados.get("feriado_id")),
            "tipo_calendario_id": dados["tipo_calendario_id"],
            "tipo_evento_id": dados["tipo_evento_id"],
            "dre_id": _vazio_para_nulo(dados.get("dre_id")),
            "ue_id": _vazio_para_nulo(dados.get("ue_id")),
        }

    def _evento_do_motor(
        self,
        evento_id: int | None,
        campos: Mapping[str, Any],
        tipo: Mapping[str, Any],
    ) -> EventoDominio:
        """Converte o evento para o formato que o motor valida.

        Args:
            evento_id: Evento sendo alterado; nulo no cadastro.
            campos: Campos do evento a gravar.
            tipo: Tipo do evento.

        Returns:
            Evento do motor de dias letivos.
        """
        return EventoDominio(
            id=evento_id,
            tipo_codigo=int(tipo["codigo"]),
            tipo_letivo=int(tipo["letivo"]),
            tipo_local_ocorrencia=int(tipo["local_ocorrencia"]),
            letivo=int(campos["letivo"]),
            inicio=campos["data_inicio"],
            fim=campos["data_fim"],
            dre_codigo=campos["dre_id"],
            ue_codigo=campos["ue_id"],
        )

    def _calendario(
        self, campos: Mapping[str, Any], evento_id: int | None
    ) -> Calendario:
        """Monta o calendário do evento para a validação.

        Args:
            campos: Campos do evento a gravar.
            evento_id: Evento sendo alterado; ele sai do calendário para
                não ser validado contra si mesmo.

        Returns:
            Calendário da UE do evento, ou da SME quando não há UE.

        Raises:
            ErroDominio: ``CALENDARIO_NAO_ENCONTRADO`` quando o tipo de
                calendário não existe ou foi excluído.
        """
        calendario = montar_calendario(
            campos["tipo_calendario_id"], campos["ue_id"]
        )
        if evento_id is None:
            return calendario
        return _sem_o_evento(calendario, evento_id)

    def _validar_no_motor(
        self,
        evento: EventoDominio,
        calendario: Calendario,
        data_confirmada: bool,
    ) -> None:
        """Valida o evento contra as regras do calendário.

        Args:
            evento: Evento do motor.
            calendario: Calendário do evento.
            data_confirmada: Se o usuário já confirmou a data.

        Raises:
            ErroDominio: Pedindo a confirmação quando a única violação é a
                Liberação Excepcional fora do período; com os dados do
                motor nas demais violações.
        """
        violacoes = validar_evento(evento, calendario, data_confirmada)
        if not violacoes:
            return
        codigos = {violacao.codigo for violacao in violacoes}
        if codigos == {CodigoViolacao.LIBERACAO_FORA_DO_PERIODO}:
            raise _erro(CodigoErroEvento.CONFIRMACAO_NECESSARIA, violacoes)
        raise _erro(CodigoErroEvento.VALIDACAO, violacoes)


class ServicoTipoEvento:
    """Define os casos de uso de tipos de evento."""

    def __init__(
        self,
        repositorio: RepositorioTipoEvento | None = None,
        validador: ValidadorTipoEvento | None = None,
    ) -> None:
        """Configura os repositórios usados pelos casos de uso.

        Args:
            repositorio: Persistência dos tipos de calendário.
            validador: Validação dos campos do tipo de calendário.
        """
        self.repositorio = repositorio or RepositorioTipoEvento()
        self.validador = validador or ValidadorTipoEvento()

    @staticmethod
    def _limpa_espacos_em_branco_descricao(descricao: str) -> str:
        """Limpa os espaços em branco da descrição.

        Args:
            descricao: Descrição a ser limpa.

        Returns:
            Descrição sem espaços em branco nas extremidades e sem
                espaços consecutivos entre as palavras.
        """
        return " ".join(descricao.split())

    @staticmethod
    def _preparar_filtros_listagem(
        descricao: str | None, local_ocorrencia: int | None, letivo: int | None
    ) -> FiltroListagemTipoEvento:
        """Prepara os filtros para a listagem de tipos de evento.

        Args:
            descricao: Descrição do tipo de evento.
            local_ocorrencia: Local de ocorrência do tipo de evento.
            letivo: Indicador se o tipo de evento é letivo.

        Returns:
            Filtros preparados para a consulta.
        """
        filtros_preparados: FiltroListagemTipoEvento = {}

        if descricao:
            filtros_preparados["descricao__icontains"] = descricao
        if local_ocorrencia:
            filtros_preparados["local_ocorrencia"] = local_ocorrencia
        if letivo:
            filtros_preparados["letivo"] = letivo

        return filtros_preparados

    def listar(
        self,
        pagina_atual: int = PAGINA_PADRAO_PAGINACAO,
        tamanho_pagina: int = QUANTIDADE_REGISTROS_PADRAO,
        filtros: Mapping[str, Any] = {},
    ) -> RespostaPaginada:
        """Lista uma página de tipos de evento.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            filtros: Filtros a serem aplicados na consulta.
        """
        descricao: str = self._limpa_espacos_em_branco_descricao(
            filtros.get("descricao__icontains", "")
        )
        local_ocorrencia: int | None = filtros.get("local_ocorrencia", None)
        letivo: int | None = filtros.get("letivo", None)

        self.validador.validar_parametros_listagem(
            pagina_atual=pagina_atual,
            tamanho_pagina=tamanho_pagina,
            descricao=descricao,
            local_ocorrencia=local_ocorrencia,
            letivo=letivo,
        )

        filtros_preparados: FiltroListagemTipoEvento = (
            self._preparar_filtros_listagem(
                descricao=descricao,
                local_ocorrencia=local_ocorrencia,
                letivo=letivo,
            )
        )

        return self.repositorio.listar_com_filtros(
            pagina_atual=pagina_atual,
            tamanho_pagina=tamanho_pagina,
            filtros=filtros_preparados,
        )

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Insere um tipo de evento."""
        dados_tratados = {
            **dados,
            "descricao": self._limpa_espacos_em_branco_descricao(
                str(dados.get("descricao", ""))
            ),
        }
        dados_persistencia = self.validador.validar(dados_tratados)
        existe_duplicacao = self.repositorio.existe_com_descricao(
            self._limpa_espacos_em_branco_descricao(
                dados_persistencia["descricao"]
            )
        )

        self.validador.mensagem_descricao_duplicada(existe_duplicacao)

        return cast(
            ItemTipoEvento,
            self.repositorio.inserir(
                dados=dados_persistencia,
                usuario=usuario,
            ),
        )

    def obter_por_codigo_uuid(
        self,
        codigo_uuid: object,
    ) -> ItemTipoEvento:
        """Obtém um tipo de evento pelo código UUID."""
        codigo_uuid_validado = self.validador.validar_codigos_uuid(
            [codigo_uuid]
        )

        try:
            return cast(
                ItemTipoEvento,
                self.repositorio.obter_por_uuid(
                    codigo_uuid=codigo_uuid_validado[0]
                ),
            )
        except ObjectDoesNotExist:
            self.validador.mensagem_evento_nao_encontrado(existente=False)
            raise

    def atualizar(
        self,
        codigo_uuid: object,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Atualiza um tipo de evento."""
        codigo_uuid_validado = self.validador.validar_codigos_uuid(
            [codigo_uuid]
        )
        codigo_uuid_verificado = codigo_uuid_validado[0]
        registro_atual = self.obter_por_codigo_uuid(codigo_uuid_verificado)
        possui_eventos = registro_atual["possui_eventos"]
        dados_atualizacao = self._preparar_dados_atualizacao(
            dados,
            registro_atual,
            possui_eventos,
        )
        dados_tratados = {
            **dados_atualizacao,
            "descricao": self._limpa_espacos_em_branco_descricao(
                str(dados_atualizacao.get("descricao", ""))
            ),
        }
        dados_persistencia = self.validador.validar(dados_tratados)

        existe_duplicacao = self.repositorio.existe_com_descricao(
            self._limpa_espacos_em_branco_descricao(
                dados_persistencia["descricao"]
            ),
            codigo_uuid_verificado,
        )

        self.validador.mensagem_descricao_duplicada(existe_duplicacao)

        return cast(
            ItemTipoEvento,
            self.repositorio.atualizar_por_uuid(
                codigo_uuid=codigo_uuid_verificado,
                dados=dados,
                usuario=usuario,
            ),
        )

    def excluir(
        self,
        identificadores: Sequence[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int | None:
        """Exclui tipos de evento."""
        return self.repositorio.excluir(
            identificadores=identificadores, usuario=usuario
        )

    def excluir_por_codigos_uuid(
        self,
        codigos_uuid: Sequence[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int | None:
        """Exclui tipos de evento."""
        codigos_uuid_validados = self.validador.validar_codigos_uuid(
            list(codigos_uuid)
        )

        possui_eventos = self.repositorio.possui_eventos(
            codigos_uuid=codigos_uuid_validados
        )

        self.validador.mensagem_exclusao_bloqueada_por_eventos(possui_eventos)

        return self.repositorio.excluir_por_uuids(
            codigos_uuid=list(codigos_uuid_validados),
            usuario=usuario,
        )

    @staticmethod
    def _preparar_dados_atualizacao(
        dados: Mapping[str, object],
        registro_atual: Mapping[str, object],
        possui_eventos: bool,
    ) -> dict[str, object]:
        """Mantém campos protegidos quando existem eventos vinculados.

        Args:
            dados: Campos recebidos para atualização.
            registro_atual: Dados persistidos antes da alteração.
            possui_eventos: Indica a existência de eventos vinculados.

        Returns:
            Campos atualizáveis com os valores protegidos preservados.
        """
        dados_atualizacao = dict(dados)
        if possui_eventos:
            dados_atualizacao = {
                **registro_atual,
                "ativo": dados_atualizacao.get("ativo"),
            }
        return dados_atualizacao
