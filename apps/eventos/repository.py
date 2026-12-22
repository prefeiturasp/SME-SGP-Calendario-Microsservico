"""Acesso ao banco do app eventos.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, NotRequired, TypedDict, cast
from uuid import UUID

from django.db import models, transaction
from django.db.models import Q, QuerySet
from django.db.models.functions import Coalesce, Lower, Trim
from django.utils import timezone

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.calendario.models import Dre, FeriadoCalendario, TipoCalendario, Ue
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    LocalOcorrencia,
    StatusEvento,
)
from apps.core.models import AcaoOutbox
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento, EventoFechamento, EventoTipo

CAMPOS_LISTA = (
    "id",
    "codigo_uuid",
    "tipo_calendario_id",
    "tipo_calendario__codigo_uuid",
    "nome",
    "tipo_evento_id",
    "tipo_evento__descricao",
    "tipo_evento__codigo",
    "feriado_id",
    "dre_id",
    "ue_id",
    "status",
    "criado_por",
    "criado_rf",
    "criado_em",
    "data_inicio",
    "data_fim",
)

CAMPOS_PUBLICOS_TIPO_EVENTO = (
    "id",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
    "ativo",
    "concomitancia",
    "criado_em",
    "criado_por",
    "criado_rf",
    "dependencia",
    "possui_eventos",
    "descricao",
    "letivo",
    "local_ocorrencia",
    "tipo_data",
    "somente_leitura",
    "codigo_uuid",
)


@dataclass(frozen=True)
class FiltroEventosDoPeriodo:
    """Critérios da consulta de eventos de um mês ou de um dia.

    Attributes:
        tipo_calendario_id: Calendário dos eventos.
        inicio: Primeiro dia do período.
        fim: Último dia do período.
        dre_codigo: DRE consultada.
        ue_codigo: UE consultada, junto com a DRE.
        evento_sme: Mantém os eventos da SME.
        inclui_pendentes: Mostra os eventos aguardando aprovação.
        criador_rf: RF do usuário, que vê os próprios eventos pendentes.
        esconde_local_dre: Tira os tipos de evento com local DRE.
        so_itinerancia_paai: Mostra só a Itinerância PAAI.
        esconde_itinerancia_paai: Tira a Itinerância PAAI.
    """

    tipo_calendario_id: int
    inicio: date
    fim: date
    dre_codigo: str | None = None
    ue_codigo: str | None = None
    evento_sme: bool = True
    inclui_pendentes: bool = False
    criador_rf: str | None = None
    esconde_local_dre: bool = False
    so_itinerancia_paai: bool = False
    esconde_itinerancia_paai: bool = False


def _do_perfil(filtro: FiltroEventosDoPeriodo) -> Q:
    """Seleciona os eventos que o perfil vê pelo nível e pela situação.

    Sem DRE, entram os eventos da SME; com DRE, também os da DRE sem UE;
    com UE, também os da UE.
    """
    situacoes = [StatusEvento.APROVADO]
    if filtro.inclui_pendentes:
        situacoes.append(StatusEvento.AGUARDANDO_APROVACAO)
    nivel = Q(dre_id__isnull=True)
    if filtro.dre_codigo:
        nivel |= Q(dre_id=filtro.dre_codigo, ue_id__isnull=True)
        if filtro.ue_codigo:
            nivel |= Q(dre_id=filtro.dre_codigo, ue_id=filtro.ue_codigo)
    visiveis = nivel & Q(status__in=situacoes)
    itinerancia = Q(tipo_evento__codigo=CodigoTipoEvento.ITINERANCIA_PAAI)
    if filtro.so_itinerancia_paai:
        return visiveis & itinerancia
    if filtro.esconde_itinerancia_paai:
        return visiveis & ~itinerancia
    return visiveis


def _do_criador(filtro: FiltroEventosDoPeriodo) -> Q:
    """Seleciona os eventos pendentes criados pelo próprio usuário.

    Com DRE, só os dessa DRE; com UE, só os dessa UE.
    """
    if not filtro.criador_rf:
        return Q(pk__in=[])
    criados = Q(
        status=StatusEvento.AGUARDANDO_APROVACAO, criado_rf=filtro.criador_rf
    )
    if filtro.dre_codigo:
        criados &= Q(dre_id=filtro.dre_codigo)
    if filtro.ue_codigo:
        criados &= Q(ue_id=filtro.ue_codigo)
    return criados


class FiltroListagemTipoEvento(TypedDict):
    """Representa metadados de um filtro para listagem de tipos de eventos."""

    descricao__icontains: NotRequired[str]
    local_ocorrencia: NotRequired[int]
    letivo: NotRequired[int]


class ItemTipoEvento(TypedDict):
    """Representa metadados de um tipo de evento."""

    id: int
    alterado_em: str
    alterado_por: str
    alterado_rf: str
    ativo: bool
    concomitancia: bool
    criado_em: str
    criado_por: str
    criado_rf: str
    dependencia: bool
    possui_eventos: bool
    descricao: str
    letivo: bool
    local_ocorrencia: int
    tipo_data: str
    somente_leitura: bool
    codigo_uuid: str


class RepositorioTipoEvento(RepositorioBase[EventoTipo]):
    """Persiste tipos de evento com as operações compartilhadas."""

    campos_publicos = CAMPOS_PUBLICOS_TIPO_EVENTO

    def __init__(self) -> None:
        """Configura o model de tipo de evento."""
        super().__init__(EventoTipo)

    def listar_ativos(self) -> list[dict[str, object]]:
        """Lista os tipos de evento ativos.

        Returns:
            Tipos ativos e não excluídos, em ordem de identificador.
        """
        tipos = self.gerenciador.filter(ativo=True, excluido=False)
        return cast(
            list[dict[str, object]], list(tipos.order_by("id").values())
        )

    def obter_feriado_ativo(self) -> dict[str, object]:
        """Obtém o tipo de evento ativo usado pelos feriados.

        Returns:
            Dados internos do tipo de evento Feriado.

        Raises:
            ObjectDoesNotExist: Quando o tipo não está cadastrado e ativo.
        """
        registro = self.gerenciador.values().get(
            codigo=CodigoTipoEvento.FERIADO,
            ativo=True,
            excluido=False,
        )
        return cast(dict[str, object], registro)

    def obter_ativo_por_codigo(
        self, codigo: CodigoTipoEvento
    ) -> dict[str, object]:
        """Obtém um tipo de evento ativo pelo código de negócio."""
        registro = (
            self.gerenciador.filter(
                codigo=codigo,
                ativo=True,
                excluido=False,
            )
            .order_by("id")
            .values()
            .first()
        )
        if registro is None:
            raise EventoTipo.DoesNotExist
        return cast(dict[str, object], registro)

    def _registros_enriquecidos(self) -> models.QuerySet[EventoTipo]:
        """Monta a consulta comum dos retornos públicos do repository.

        Returns:
            Tipos de evento ativos com indicador de eventos.
        """
        eventos = Evento.objects.filter(tipo_evento_id=models.OuterRef("pk"))
        return self.gerenciador.filter(excluido=False).annotate(
            possui_eventos=models.Exists(eventos),
        )

    def _registros_publicos(self) -> models.QuerySet[EventoTipo]:
        """Monta a consulta usada pelos retornos públicos do repositório.

        Returns:
            Tipos de evento ativos com indicador de eventos.
        """
        return self._registros_enriquecidos()

    def listar_com_filtros(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
        filtros: FiltroListagemTipoEvento,
    ) -> RespostaPaginada:
        """Lista tipos de evento ativos sem expor suas chaves primárias.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            filtros: Filtros para a listagem.

        Returns:
            Itens enriquecidos e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros são negativos.
        """
        registros = (
            self._registros_enriquecidos()
            .filter(**filtros)
            .order_by("-criado_em", "-id")
        )
        return self._paginar(
            registros,
            pagina_atual,
            tamanho_pagina,
            self.campos_publicos,
        )

    def existe_com_descricao(
        self,
        descricao: str,
        codigo_uuid_desconsiderado: UUID | str | None = None,
    ) -> bool:
        """Verifica se existe um tipo ativo com a descrição normalizada.

        Args:
            descricao: Descrição sem espaços nas extremidades.
            codigo_uuid_desconsiderado: Registro ignorado na comparação.

        Returns:
            ``True`` quando outro registro ativo possui o mesmo nome.
        """
        registros = (
            self.gerenciador.filter(excluido=False)
            .annotate(descricao_normalizada=Lower(Trim("descricao")))
            .filter(descricao_normalizada=descricao.lower())
        )
        if codigo_uuid_desconsiderado is not None:
            registros = registros.exclude(
                codigo_uuid=codigo_uuid_desconsiderado
            )
        return registros.exists()

    def possui_eventos(self, codigos_uuid: list[UUID]) -> bool:
        """Informa se existe qualquer evento vinculado ao tipo.

        A consulta considera também eventos excluídos logicamente.

        Args:
            codigos_uuid: Identificador público do tipo de evento.

        Returns:
            ``True`` quando existe ao menos um evento vinculado.
        """
        return self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid,
            eventos__isnull=False,
        ).exists()


class RepositorioEvento(RepositorioBase[Evento]):
    """Persiste eventos e monta as consultas de lista e detalhe."""

    def __init__(self) -> None:
        """Configura o model de evento."""
        super().__init__(Evento)

    def existe_para_calendario_e_feriado(
        self,
        tipo_calendario_id: int,
        feriado_id: int,
        ignorar_evento_id: int | None = None,
    ) -> bool:
        """Verifica se o calendário já possui evento para o feriado.

        Args:
            tipo_calendario_id: Chave interna do tipo de calendário.
            feriado_id: Chave interna do feriado.
            ignorar_evento_id: Evento desconsiderado na verificação, como
                o próprio evento em alteração.

        Returns:
            ``True`` quando a associação já existe.
        """
        eventos = self.gerenciador.filter(
            tipo_calendario_id=tipo_calendario_id,
            feriado_id=feriado_id,
            excluido=False,
        )
        if ignorar_evento_id is not None:
            eventos = eventos.exclude(id=ignorar_evento_id)
        return eventos.exists()

    def bloquear_calendario(self, tipo_calendario_id: int) -> None:
        """Bloqueia o calendário durante a inclusão de feriados.

        Deve ser chamado dentro de ``transaction.atomic``.

        Args:
            tipo_calendario_id: Chave interna do calendário de destino.

        Raises:
            ObjectDoesNotExist: Quando o calendário não existe.
        """
        TipoCalendario.objects.select_for_update().get(pk=tipo_calendario_id)

    def obter_feriado_ativo(self, feriado_id: int) -> dict[str, Any]:
        """Consulta o feriado ativo selecionado no cadastro do evento.

        Args:
            feriado_id: Chave interna do feriado.

        Returns:
            Tipo e data do feriado.

        Raises:
            ObjectDoesNotExist: Quando o feriado não existe, está inativo
                ou foi excluído.
        """
        return cast(
            dict[str, Any],
            FeriadoCalendario.objects.values("tipo", "data_feriado").get(
                pk=feriado_id, ativo=True, excluido=False
            ),
        )

    def atualizar_incluindo_excluido(
        self,
        identificador: int,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Atualiza e, quando necessário, reativa um evento de fechamento."""
        with transaction.atomic():
            instancia = self.gerenciador.select_for_update().get(
                pk=identificador
            )
            for campo, valor in dados.items():
                setattr(instancia, campo, valor)
            instancia.marcar_alteracao(usuario)
            instancia.save(
                update_fields=[
                    *dados,
                    "alterado_em",
                    "alterado_por",
                    "alterado_rf",
                ]
            )
            self.repositorio_outbox.inserir_registro(
                instancia,
                AcaoOutbox.ALTERAR,
            )
            registro = self._obter_dados(instancia.pk)
        return registro

    def id_do_calendario(self, codigo_uuid: UUID) -> int:
        """Obtém a chave interna de um tipo de calendário ativo.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.

        Returns:
            Identificador do tipo de calendário.

        Raises:
            ObjectDoesNotExist: Quando o calendário não existe ou foi
                excluído.
        """
        return cast(
            int,
            TipoCalendario.objects.values_list("id", flat=True).get(
                codigo_uuid=codigo_uuid, excluido=False
            ),
        )

    def id_e_ano_do_calendario(self, codigo_uuid: UUID) -> tuple[int, int]:
        """Obtém a chave interna e o ano letivo de um calendário ativo.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.

        Returns:
            Identificador e ano letivo do tipo de calendário.

        Raises:
            ObjectDoesNotExist: Quando o calendário não existe ou foi
                excluído.
        """
        return cast(
            tuple[int, int],
            TipoCalendario.objects.values_list("id", "ano_letivo").get(
                codigo_uuid=codigo_uuid, excluido=False
            ),
        )

    def id_do_feriado(self, codigo_uuid: UUID) -> int:
        """Obtém a chave interna de um feriado ativo.

        Args:
            codigo_uuid: Código UUID do feriado.

        Returns:
            Identificador do feriado.

        Raises:
            ObjectDoesNotExist: Quando o feriado não existe ou foi excluído.
        """
        return cast(
            int,
            FeriadoCalendario.objects.values_list("id", flat=True).get(
                codigo_uuid=codigo_uuid, excluido=False
            ),
        )

    def listar_filtrado(
        self,
        filtro: Mapping[str, Any],
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página de eventos de um calendário.

        Sem DRE no filtro, entram os eventos de todas as DREs e UEs. Com
        DRE, entram só os eventos dela; com DRE e UE, só os da UE. Os
        eventos de toda a rede vêm apenas com o indicador próprio. Fora
        desses critérios, a abrangência do usuário recorta o que ele vê.

        Args:
            filtro: Critérios da busca: calendário (obrigatório), DRE, UE,
                tipo de evento, trecho do nome, período, indicador de
                eventos de toda a rede e abrangência do usuário.
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Itens da página e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros de paginação são negativos.
        """
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(
                "Os parâmetros de paginação não podem ser negativos."
            )
        eventos = self._aplicar_filtro(filtro)
        inicio = pagina_atual * tamanho_pagina
        linhas = list(
            eventos.values(*CAMPOS_LISTA)[inicio : inicio + tamanho_pagina]
        )
        nomes = self._nomes_de_dre_e_ue(linhas)
        return {
            "itens": [self._montar_item(linha, nomes) for linha in linhas],
            "tamanho_pagina": tamanho_pagina,
            "total_itens": eventos.count(),
            "pagina_atual": pagina_atual,
        }

    def obter_por_uuid(
        self, codigo_uuid: UUID | str, *, bloquear: bool = False
    ) -> dict[str, object]:
        """Obtém um evento ativo pelo código UUID.

        Args:
            codigo_uuid: Código UUID do evento.
            bloquear: Mantém o registro bloqueado durante a alteração.

        Returns:
            Todos os campos do evento.

        Raises:
            ObjectDoesNotExist: Quando o evento não existe ou foi excluído.
        """
        registros = self.gerenciador.all()
        if bloquear:
            registros = registros.select_for_update()
        evento = registros.values().get(
            codigo_uuid=codigo_uuid, excluido=False
        )
        return cast(dict[str, object], evento)

    def obter_detalhe(self, codigo_uuid: UUID) -> dict[str, object]:
        """Obtém um evento ativo com os bimestres vinculados.

        Args:
            codigo_uuid: Código UUID do evento.

        Returns:
            Todos os campos do evento, os códigos UUID do calendário e do
            feriado e a lista de bimestres.

        Raises:
            ObjectDoesNotExist: Quando o evento não existe ou foi excluído.
        """
        evento = cast(
            dict[str, object],
            self.gerenciador.annotate(
                tipo_calendario_uuid=models.F("tipo_calendario__codigo_uuid"),
                feriado_uuid=models.F("feriado__codigo_uuid"),
            )
            .values()
            .get(codigo_uuid=codigo_uuid, excluido=False),
        )
        bimestres = (
            EventoFechamento.objects.filter(
                evento_id=cast(int, evento["id"]), excluido=False
            )
            .exclude(fechamento__periodo_escolar__isnull=True)
            .order_by("fechamento__periodo_escolar__bimestre")
            .values_list("fechamento__periodo_escolar__bimestre", flat=True)
        )
        return {
            **evento,
            "bimestre": list(bimestres),
            "originado_por_fechamento": self.originado_por_fechamento(
                cast(int, evento["id"])
            ),
        }

    def originado_por_fechamento(self, evento_id: int) -> bool:
        """Indica se o evento foi gerado pelo cadastro de fechamento."""
        return EventoFechamento.objects.filter(
            evento_id=evento_id,
            excluido=False,
        ).exists()

    def listar_por_uuids(
        self, codigos_uuid: Sequence[UUID], *, bloquear: bool = False
    ) -> list[dict[str, object]]:
        """Lista os eventos ativos de uma lista de códigos UUID.

        Args:
            codigos_uuid: Códigos UUID dos eventos.
            bloquear: Mantém os registros bloqueados durante a exclusão.

        Returns:
            Eventos encontrados; códigos inexistentes ou excluídos ficam de
            fora.
        """
        eventos = self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid, excluido=False
        )
        if bloquear:
            eventos = eventos.select_for_update()
        return cast(
            list[dict[str, object]], list(eventos.order_by("id").values())
        )

    def listar_ids_da_serie(
        self, evento_pai_id: int, excluir_id: int, a_partir_de: date
    ) -> list[int]:
        """Lista os eventos ativos de uma série a partir de uma data.

        Args:
            evento_pai_id: Primeiro evento da série.
            excluir_id: Evento que não entra na lista.
            a_partir_de: Primeira data de início incluída.

        Returns:
            Identificadores em ordem de data e de identificador.
        """
        eventos = self.gerenciador.filter(
            evento_pai_id=evento_pai_id,
            excluido=False,
            data_inicio__gte=a_partir_de,
        ).exclude(pk=excluir_id)
        return list(
            eventos.order_by("data_inicio", "id").values_list("id", flat=True)
        )

    def listar_do_periodo(
        self, filtro: FiltroEventosDoPeriodo
    ) -> list[dict[str, Any]]:
        """Lista os eventos que têm algum dia no período.

        Entram os eventos que o perfil vê e os pendentes criados pelo
        próprio usuário, sem repetir evento.

        Args:
            filtro: Calendário, período, DRE, UE e o que o perfil vê.

        Returns:
            Datas, códigos, nome, descrição e tipo de cada evento.
        """
        eventos = self.gerenciador.filter(
            Q(data_fim__gte=filtro.inicio)
            | Q(data_fim__isnull=True, data_inicio__gte=filtro.inicio),
            excluido=False,
            tipo_calendario_id=filtro.tipo_calendario_id,
            data_inicio__lte=filtro.fim,
            tipo_evento__ativo=True,
            tipo_evento__excluido=False,
        ).filter(_do_perfil(filtro) | _do_criador(filtro))
        if not filtro.evento_sme:
            eventos = eventos.exclude(dre_id__isnull=True, ue_id__isnull=True)
        if filtro.esconde_local_dre:
            eventos = eventos.exclude(
                tipo_evento__local_ocorrencia=LocalOcorrencia.DRE
            )
        linhas = cast(
            list[dict[str, Any]],
            list(
                eventos.values(
                    "codigo_uuid",
                    "nome",
                    "descricao",
                    "data_inicio",
                    "data_fim",
                    "dre_id",
                    "ue_id",
                    "tipo_evento__descricao",
                )
            ),
        )
        for linha in linhas:
            linha["tipo_evento"] = linha.pop("tipo_evento__descricao")
        return linhas

    def _aplicar_filtro(self, filtro: Mapping[str, Any]) -> QuerySet[Evento]:
        """Monta a consulta de eventos com os critérios do filtro.

        Args:
            filtro: Critérios da busca.

        Returns:
            Eventos ativos do calendário, do criado ou alterado mais
            recentemente ao mais antigo; no empate, o último gravado vem
            primeiro.
        """
        eventos = self.gerenciador.filter(
            excluido=False,
            tipo_calendario_id=filtro["tipo_calendario_id"],
        )
        eventos = self._recortar_pela_abrangencia(
            eventos, filtro.get("abrangencia")
        )
        if filtro.get("eh_eventos_toda_rede"):
            eventos = eventos.filter(dre_id__isnull=True, ue_id__isnull=True)
        elif filtro.get("dre_id"):
            eventos = eventos.filter(dre_id=filtro["dre_id"])
            if filtro.get("ue_id"):
                eventos = eventos.filter(ue_id=filtro["ue_id"])
        if filtro.get("tipo_evento_id"):
            eventos = eventos.filter(tipo_evento_id=filtro["tipo_evento_id"])
        if filtro.get("nome_evento"):
            eventos = eventos.filter(nome__icontains=filtro["nome_evento"])
        inicio = filtro.get("data_inicio")
        if inicio:
            eventos = eventos.filter(
                Q(data_fim__gte=inicio)
                | Q(data_fim__isnull=True, data_inicio__gte=inicio)
            )
        fim = filtro.get("data_fim")
        if fim:
            eventos = eventos.filter(data_inicio__lte=fim)
        return eventos.order_by(
            Coalesce("alterado_em", "criado_em").desc(), "-id"
        )

    def _recortar_pela_abrangencia(
        self,
        eventos: QuerySet[Evento],
        abrangencia: AbrangenciaVigente | None,
    ) -> QuerySet[Evento]:
        """Mantém só os eventos que a abrangência do usuário vê.

        Args:
            eventos: Consulta de eventos.
            abrangencia: Abrangência do usuário; sem ela, nada é recortado.

        Returns:
            Eventos de toda a rede e os das DREs ou UEs do usuário. O nível
            SME vê todos.
        """
        if abrangencia is None or abrangencia.nivel == TipoNivelAcesso.SME:
            return eventos
        visiveis = Q(dre_id__isnull=True)
        if abrangencia.nivel == TipoNivelAcesso.DRE:
            visiveis |= Q(dre_id__in=abrangencia.dres)
        else:
            for dre, ue in abrangencia.ues:
                visiveis |= Q(dre_id=dre, ue_id=ue)
        return eventos.filter(visiveis)

    def _nomes_de_dre_e_ue(
        self, linhas: list[dict[str, Any]]
    ) -> dict[str, dict[str, str | None]]:
        """Busca em lote os nomes das DREs e UEs de uma página.

        Args:
            linhas: Eventos da página.

        Returns:
            Nomes de DREs e de UEs, cada grupo indexado pelo código.
        """
        codigos_dre = {linha["dre_id"] for linha in linhas if linha["dre_id"]}
        codigos_ue = {linha["ue_id"] for linha in linhas if linha["ue_id"]}
        dres = Dre.objects.filter(dre_id__in=codigos_dre)
        ues = Ue.objects.filter(ue_id__in=codigos_ue)
        return {
            "dre": {
                codigo: nome
                for codigo, nome in dres.values_list("dre_id", "nome")
                if codigo is not None
            },
            "ue": {
                codigo: nome
                for codigo, nome in ues.values_list("ue_id", "nome")
                if codigo is not None
            },
        }

    def _montar_item(
        self,
        linha: dict[str, Any],
        nomes: dict[str, dict[str, str | None]],
    ) -> dict[str, object]:
        """Converte uma linha da consulta no item da lista.

        Args:
            linha: Evento como saiu da consulta.
            nomes: Nomes de DREs e UEs da página.

        Returns:
            Item com o tipo agrupado, o código UUID do calendário e a
            descrição da DRE ou UE.
        """
        item = dict(linha)
        feriado_id = item.pop("feriado_id")
        codigo_tipo = item.pop("tipo_evento__codigo")
        item["pode_excluir"] = (
            feriado_id is None and codigo_tipo != CodigoTipoEvento.FERIADO
        )
        item["tipo_calendario_uuid"] = item.pop("tipo_calendario__codigo_uuid")
        descricao_tipo = item.pop("tipo_evento__descricao")
        item["tipo_evento"] = {
            "id": item["tipo_evento_id"],
            "descricao": descricao_tipo,
        }
        item["descricao_dre_ue"] = nomes["ue"].get(item["ue_id"]) or nomes[
            "dre"
        ].get(item["dre_id"])
        return item


class RepositorioEventoFechamento(RepositorioBase[EventoFechamento]):
    """Persiste a origem dos eventos criados pelo fechamento bimestral."""

    def __init__(self) -> None:
        """Configura o model do vínculo evento-fechamento."""
        super().__init__(EventoFechamento)

    def obter_por_fechamento(
        self,
        fechamento_id: int,
        *,
        bloquear: bool = False,
    ) -> dict[str, object] | None:
        """Obtém o vínculo mais recente, preferindo o registro ativo."""
        registros = self.gerenciador.filter(fechamento_id=fechamento_id)
        if bloquear:
            registros = registros.select_for_update()
        registro = (
            registros.order_by("excluido", "-id")
            .values("id", "evento_id", "fechamento_id", "excluido")
            .first()
        )
        return cast(dict[str, object] | None, registro)

    @transaction.atomic
    def garantir_vinculo(
        self,
        evento_id: int,
        fechamento_id: int,
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Cria o vínculo ou reativa o registro já associado ao bimestre."""
        existente = self.obter_por_fechamento(
            fechamento_id,
            bloquear=True,
        )
        if existente is None:
            return self.inserir(
                {
                    "evento_id": evento_id,
                    "fechamento_id": fechamento_id,
                },
                usuario,
            )
        if not existente["excluido"] and existente["evento_id"] == evento_id:
            return existente

        instancia = self.gerenciador.get(pk=cast(int, existente["id"]))
        instancia.evento_id = evento_id
        instancia.excluido = False
        instancia.alterado_em = timezone.now()
        instancia.alterado_por = usuario.nome
        instancia.alterado_rf = usuario.rf
        instancia.save(
            update_fields=[
                "evento_id",
                "excluido",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            ]
        )
        self.repositorio_outbox.inserir_registro(
            instancia,
            AcaoOutbox.ALTERAR,
        )
        return self._obter_dados(instancia.pk)
