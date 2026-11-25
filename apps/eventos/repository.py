"""Acesso ao banco do app eventos.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from collections.abc import Mapping
from typing import NotRequired, TypedDict, cast
from uuid import UUID

from django.db import models
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento, EventoTipo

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
            evento__isnull=False,
        ).exists()
