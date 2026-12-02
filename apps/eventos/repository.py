"""Acesso ao banco do app eventos.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any, NotRequired, TypedDict, cast
from uuid import UUID

from django.db import models
from django.db.models import Q, QuerySet
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from apps.calendario.models import Dre, Ue
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento, EventoFechamento, EventoTipo

CAMPOS_LISTA = (
    "id",
    "codigo_uuid",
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

    def _registros_enriquecidos(self) -> models.QuerySet[EventoTipo]:
        """Monta a consulta comum dos retornos públicos do repository.

        Returns:
            Tipos de evento ativos com indicador de eventos.
        """
        eventos = Evento.objects.filter(tipo_evento_id=models.OuterRef("pk"))
        return self.gerenciador.filter(excluido=False).annotate(
            possui_eventos=models.Exists(eventos),
        )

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
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(
                "Os parâmetros de paginação não podem ser negativos."
            )
        registros = (
            self._registros_enriquecidos().filter(**filtros).order_by("id")
        )
        total_itens = registros.count()
        inicio = pagina_atual * tamanho_pagina
        fim = inicio + tamanho_pagina
        itens = [
            dict(registro)
            for registro in registros.values(*CAMPOS_PUBLICOS_TIPO_EVENTO)[
                inicio:fim
            ]
        ]
        return {
            "itens": itens,
            "tamanho_pagina": tamanho_pagina,
            "total_itens": total_itens,
            "pagina_atual": pagina_atual,
        }

    def obter_por_uuid(self, codigo_uuid: UUID | str) -> ItemTipoEvento:
        """Obtém um tipo de evento ativo pelo UUID público.

        Args:
            codigo_uuid: Identificador público do tipo de evento.

        Returns:
            Dados enriquecidos sem a chave primária interna.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi excluído.
        """
        registro = (
            self._registros_enriquecidos()
            .values(*CAMPOS_PUBLICOS_TIPO_EVENTO)
            .get(codigo_uuid=codigo_uuid)
        )
        return cast(ItemTipoEvento, registro)

    def inserir_devolve_por_uuid(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Insere e retorna um tipo identificado por UUID.

        Args:
            dados: Valores internos validados para persistência.
            usuario: Responsável pela criação.

        Returns:
            Dados enriquecidos do tipo criado.
        """
        instancia = EventoTipo(**dados)
        instancia.marcar_criacao(usuario)
        instancia.save()
        return self.obter_por_uuid(instancia.codigo_uuid)

    def atualizar_por_uuid(
        self,
        codigo_uuid: UUID | str,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Atualiza um tipo localizado pelo UUID público.

        Args:
            codigo_uuid: Identificador público do tipo de evento.
            dados: Valores internos validados para substituição.
            usuario: Responsável pela alteração.

        Returns:
            Dados enriquecidos do tipo atualizado.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi excluído.
        """
        instancia = self.gerenciador.get(
            codigo_uuid=codigo_uuid,
            excluido=False,
        )
        for campo, valor in dados.items():
            setattr(instancia, campo, valor)
        instancia.marcar_alteracao(usuario)
        instancia.save()
        return self.obter_por_uuid(codigo_uuid)

    def excluir_por_uuids(
        self,
        codigos_uuid: list[UUID | str],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente tipos localizados pelos UUIDs públicos.

        Args:
            codigos_uuid: Identificadores públicos dos tipos de evento.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos.
        """
        return self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid,
            excluido=False,
        ).update(
            excluido=True,
            alterado_em=timezone.now(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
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

    def obter_por_uuid(self, codigo_uuid: UUID) -> dict[str, object]:
        """Obtém um evento ativo pelo código UUID.

        Args:
            codigo_uuid: Código UUID do evento.

        Returns:
            Todos os campos do evento.

        Raises:
            ObjectDoesNotExist: Quando o evento não existe ou foi excluído.
        """
        evento = self.gerenciador.values().get(
            codigo_uuid=codigo_uuid, excluido=False
        )
        return cast(dict[str, object], evento)

    def obter_detalhe(self, codigo_uuid: UUID) -> dict[str, object]:
        """Obtém um evento ativo com os bimestres vinculados.

        Args:
            codigo_uuid: Código UUID do evento.

        Returns:
            Todos os campos do evento e a lista de bimestres.

        Raises:
            ObjectDoesNotExist: Quando o evento não existe ou foi excluído.
        """
        evento = self.obter_por_uuid(codigo_uuid)
        bimestres = (
            EventoFechamento.objects.filter(
                evento_id=cast(int, evento["id"]), excluido=False
            )
            .exclude(fechamento__periodo_escolar__isnull=True)
            .order_by("fechamento__periodo_escolar__bimestre")
            .values_list("fechamento__periodo_escolar__bimestre", flat=True)
        )
        return {**evento, "bimestre": list(bimestres)}

    def listar_por_uuids(
        self, codigos_uuid: Sequence[UUID]
    ) -> list[dict[str, object]]:
        """Lista os eventos ativos de uma lista de códigos UUID.

        Args:
            codigos_uuid: Códigos UUID dos eventos.

        Returns:
            Eventos encontrados; códigos inexistentes ou excluídos ficam de
            fora.
        """
        eventos = self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid, excluido=False
        )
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
