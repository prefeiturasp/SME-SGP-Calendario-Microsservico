"""Acesso ao banco do app eventos.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from django.db.models import Q, QuerySet

from apps.calendario.models import Dre, Ue
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento, EventoFechamento, EventoTipo

CAMPOS_LISTA = (
    "id",
    "tipo_calendario_id",
    "nome",
    "tipo_evento_id",
    "tipo_evento__descricao",
    "dre_id",
    "ue_id",
    "status",
    "criado_por",
    "criado_rf",
    "criado_em",
    "data_inicio",
    "data_fim",
)


class RepositorioTipoEvento(RepositorioBase[EventoTipo]):
    """Persiste tipos de evento com as operações compartilhadas."""

    def __init__(self) -> None:
        """Configura o model de tipo de evento."""
        super().__init__(EventoTipo)

    def listar_ativos(self) -> list[dict[str, object]]:
        """Lista os tipos de evento ativos.

        Returns:
            Tipos ativos e não excluídos, em ordem de identificador.
        """
        tipos = self.gerenciador.filter(ativo=True, excluido=False)
        return list(tipos.order_by("id").values())


class RepositorioEvento(RepositorioBase[Evento]):
    """Persiste eventos e monta as consultas de lista e detalhe."""

    def __init__(self) -> None:
        """Configura o model de evento."""
        super().__init__(Evento)

    def listar_filtrado(
        self,
        filtro: Mapping[str, Any],
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página de eventos de um calendário.

        Sem DRE no filtro, nenhum recorte de abrangência é aplicado. Com
        DRE, entram os eventos dela e os de toda a rede; com DRE e UE,
        entram os da UE e os de toda a rede.

        Args:
            filtro: Critérios da busca: calendário (obrigatório), DRE, UE,
                tipo de evento, trecho do nome, período e indicador de
                eventos de toda a rede.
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

    def obter_detalhe(self, evento_id: int) -> dict[str, object]:
        """Obtém um evento ativo com os bimestres vinculados.

        Args:
            evento_id: Identificador do evento.

        Returns:
            Todos os campos do evento e a lista de bimestres.

        Raises:
            ObjectDoesNotExist: Quando o evento não existe ou foi excluído.
        """
        evento = self.obter_por_id(evento_id)
        bimestres = (
            EventoFechamento.objects.filter(
                evento_id=evento_id, excluido=False
            )
            .exclude(fechamento__periodo_escolar__isnull=True)
            .order_by("fechamento__periodo_escolar__bimestre")
            .values_list("fechamento__periodo_escolar__bimestre", flat=True)
        )
        return {**evento, "bimestre": list(bimestres)}

    def listar_por_ids(
        self, identificadores: Sequence[int]
    ) -> list[dict[str, object]]:
        """Lista os eventos ativos de uma lista de identificadores.

        Args:
            identificadores: Identificadores dos eventos.

        Returns:
            Eventos encontrados; identificadores inexistentes ou excluídos
            ficam de fora.
        """
        eventos = self.gerenciador.filter(
            pk__in=identificadores, excluido=False
        )
        return list(eventos.order_by("id").values())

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

    def _aplicar_filtro(self, filtro: Mapping[str, Any]) -> QuerySet[Evento]:
        """Monta a consulta de eventos com os critérios do filtro.

        Args:
            filtro: Critérios da busca.

        Returns:
            Eventos ativos do calendário, ordenados por data e identificador.
        """
        eventos = self.gerenciador.filter(
            excluido=False,
            tipo_calendario_id=filtro["tipo_calendario_id"],
        )
        if filtro.get("eh_eventos_toda_rede"):
            eventos = eventos.filter(dre_id__isnull=True, ue_id__isnull=True)
        elif filtro.get("ue_id") and filtro.get("dre_id"):
            eventos = eventos.filter(
                Q(ue_id=filtro["ue_id"]) | Q(dre_id__isnull=True)
            )
        elif filtro.get("dre_id"):
            eventos = eventos.filter(
                Q(dre_id=filtro["dre_id"]) | Q(dre_id__isnull=True)
            )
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
        return eventos.order_by("data_inicio", "id")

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
            "dre": dict(dres.values_list("dre_id", "nome")),
            "ue": dict(ues.values_list("ue_id", "nome")),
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
            Item com o tipo agrupado e a descrição da DRE ou UE.
        """
        item = dict(linha)
        descricao_tipo = item.pop("tipo_evento__descricao")
        item["tipo_evento"] = {
            "id": item["tipo_evento_id"],
            "descricao": descricao_tipo,
        }
        item["descricao_dre_ue"] = nomes["ue"].get(item["ue_id"]) or nomes[
            "dre"
        ].get(item["dre_id"])
        return item
