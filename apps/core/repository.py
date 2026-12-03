"""Operações de persistência compartilhadas entre os apps."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TypedDict, cast
from uuid import UUID

from django.db import models
from django.utils import timezone

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.models import ModeloBase, Outbox, SituacaoOutbox


class RespostaPaginada(TypedDict):
    """Representa registros e metadados de uma página."""

    itens: list[dict[str, object]]
    tamanho_pagina: int
    total_itens: int
    pagina_atual: int


class RepositorioBase[ModeloT: ModeloBase]:
    """Oferece persistência comum para models baseados em ``ModeloBase``."""

    campos_publicos: Sequence[str] | None = None

    def __init__(self, modelo: type[ModeloT]) -> None:
        """Configura o model manipulado pelo repositório.

        Args:
            modelo: Classe concreta do model persistido.
        """
        self.modelo = modelo
        self.gerenciador = cast(
            models.Manager[ModeloT],
            modelo._default_manager,
        )

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página dos registros ativos.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Itens da página e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros são negativos.
        """
        registros = self.gerenciador.filter(excluido=False).order_by(
            self.modelo._meta.pk.name
        )
        return self._paginar(registros, pagina_atual, tamanho_pagina)

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Insere um registro com a autoria da criação.

        Args:
            dados: Valores dos campos do novo registro.
            usuario: Responsável pela criação.

        Returns:
            Registro persistido no formato de dicionário.
        """
        instancia = self.modelo(**dados)
        instancia.marcar_criacao(usuario)
        instancia.save()
        return self.obter_por_uuid(instancia.codigo_uuid)

    def obter_por_id(self, identificador: object) -> dict[str, object]:
        """Obtém um registro ativo pelo identificador.

        Args:
            identificador: Chave primária do registro.

        Returns:
            Registro persistido no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou está
                excluído logicamente.
        """
        return self._obter_dados(identificador, somente_ativos=True)

    def obter_por_uuid(
        self,
        codigo_uuid: UUID | str,
    ) -> dict[str, object]:
        """Obtém um registro ativo pelo UUID público.

        Args:
            codigo_uuid: Identificador público do registro.

        Returns:
            Registro persistido no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou está
                excluído logicamente.
        """
        registros = self._registros_publicos()
        if self.campos_publicos is None:
            registro = registros.values().get(codigo_uuid=codigo_uuid)
        else:
            registro = registros.values(*self.campos_publicos).get(
                codigo_uuid=codigo_uuid
            )
        return cast(dict[str, object], registro)

    def atualizar(
        self,
        identificador: object,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Atualiza um registro ativo e grava a autoria da alteração.

        Args:
            identificador: Chave primária do registro.
            dados: Novos valores dos campos.
            usuario: Responsável pela alteração.

        Returns:
            Registro atualizado no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou está
                excluído logicamente.
        """
        instancia = self.gerenciador.get(
            pk=identificador,
            excluido=False,
        )
        for campo, valor in dados.items():
            setattr(instancia, campo, valor)
        instancia.marcar_alteracao(usuario)
        # Regravar criado_em, lido sem fuso, desloca a data em 3h.
        instancia.save(
            update_fields=[
                *dados,
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            ]
        )
        return self._obter_dados(instancia.pk)

    def atualizar_por_uuid(
        self,
        codigo_uuid: UUID | str,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Atualiza um registro ativo localizado pelo UUID público.

        Args:
            codigo_uuid: Identificador público do registro.
            dados: Novos valores dos campos.
            usuario: Responsável pela alteração.

        Returns:
            Registro atualizado no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou está
                excluído logicamente.
        """
        instancia = self.gerenciador.get(
            codigo_uuid=codigo_uuid,
            excluido=False,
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
        return self.obter_por_uuid(codigo_uuid)

    def excluir(
        self,
        identificadores: Sequence[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente uma lista de registros ativos.

        Args:
            identificadores: Chaves primárias dos registros.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos.
        """
        quantidade = self.gerenciador.filter(
            pk__in=identificadores,
            excluido=False,
        ).update(
            excluido=True,
            alterado_em=timezone.now(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )
        return quantidade

    def excluir_por_uuids(
        self,
        codigos_uuid: Sequence[UUID | str],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente registros pelos UUIDs públicos.

        Args:
            codigos_uuid: Identificadores públicos dos registros.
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

    def _registros_publicos(self) -> models.QuerySet[ModeloT]:
        """Monta a consulta usada pelos retornos públicos do repositório.

        Returns:
            Registros ativos do model configurado.
        """
        return self.gerenciador.filter(excluido=False)

    def _paginar(
        self,
        registros: models.QuerySet[ModeloT],
        pagina_atual: int,
        tamanho_pagina: int,
        campos: Sequence[str] | None = None,
    ) -> RespostaPaginada:
        """Recorta uma consulta e monta os metadados da página.

        Args:
            registros: Consulta filtrada e ordenada.
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            campos: Campos que devem compor cada item.

        Returns:
            Itens da página e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros são negativos.
        """
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(
                "Os parâmetros de paginação não podem ser negativos."
            )
        total_itens = registros.count()
        inicio = pagina_atual * tamanho_pagina
        fim = inicio + tamanho_pagina
        valores = registros.values(*(campos or ()))
        itens = [dict(registro) for registro in valores[inicio:fim]]
        return {
            "itens": itens,
            "tamanho_pagina": tamanho_pagina,
            "total_itens": total_itens,
            "pagina_atual": pagina_atual,
        }

    def _obter_dados(
        self,
        identificador: object,
        somente_ativos: bool = False,
    ) -> dict[str, object]:
        """Obtém todos os campos persistidos de um registro.

        Args:
            identificador: Chave primária do registro.
            somente_ativos: Indica se registros excluídos devem ser
                desconsiderados.

        Returns:
            Registro persistido no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando nenhum registro atende aos filtros.
        """
        filtros = {"pk": identificador}
        if somente_ativos:
            filtros["excluido"] = False
        registro = self.gerenciador.values().get(**filtros)
        return cast(dict[str, object], registro)


class RepositorioOutbox:
    """Persiste mensagens e controla o estado de publicação da outbox."""

    def __init__(self) -> None:
        """Configura o gerenciador do model da outbox."""
        self.gerenciador = Outbox.objects

    def inserir(self, dados: Mapping[str, object]) -> dict[str, object]:
        """Insere uma mensagem pendente para sincronização.

        Args:
            dados: Conteúdo imutável e metadados da mensagem.

        Returns:
            Mensagem persistida no formato de dicionário.
        """
        mensagem = self.gerenciador.create(**dados)
        return self._obter_dados(mensagem.transaction_id)

    def listar_pendentes(
        self,
        limite: int,
        referencia: datetime | None = None,
    ) -> list[dict[str, object]]:
        """Lista mensagens pendentes cuja tentativa está liberada.

        Args:
            limite: Quantidade máxima de mensagens retornadas.
            referencia: Instante usado para avaliar a próxima tentativa.

        Returns:
            Mensagens elegíveis, das mais antigas para as mais recentes.

        Raises:
            ValueError: Quando o limite é negativo.
        """
        if limite < 0:
            raise ValueError("O limite de mensagens não pode ser negativo.")
        instante = referencia or timezone.now()
        mensagens = (
            self.gerenciador.filter(situacao=SituacaoOutbox.PENDENTE)
            .filter(
                models.Q(proxima_tentativa_em__isnull=True)
                | models.Q(proxima_tentativa_em__lte=instante)
            )
            .order_by("criado_em", "transaction_id")
            .values()[:limite]
        )
        return cast(list[dict[str, object]], list(mensagens))

    def marcar_publicada(
        self,
        transaction_id: UUID,
        publicado_em: datetime | None = None,
    ) -> dict[str, object]:
        """Registra a confirmação da publicação pelo broker.

        Args:
            transaction_id: Identificador da mensagem confirmada.
            publicado_em: Instante da confirmação.

        Returns:
            Mensagem atualizada no formato de dicionário.

        Raises:
            Outbox.DoesNotExist: Quando a mensagem pendente não existe.
        """
        quantidade = self.gerenciador.filter(
            transaction_id=transaction_id,
            situacao=SituacaoOutbox.PENDENTE,
        ).update(
            situacao=SituacaoOutbox.PUBLICADA,
            publicado_em=publicado_em or timezone.now(),
            proxima_tentativa_em=None,
            ultimo_erro=None,
        )
        self._exigir_atualizacao(quantidade)
        return self._obter_dados(transaction_id)

    def registrar_falha(
        self,
        transaction_id: UUID,
        ultimo_erro: str,
        proxima_tentativa_em: datetime | None,
    ) -> dict[str, object]:
        """Registra uma tentativa de publicação sem sucesso.

        Args:
            transaction_id: Identificador da mensagem não publicada.
            ultimo_erro: Descrição da falha devolvida pela mensageria.
            proxima_tentativa_em: Instante a partir do qual pode haver retry.

        Returns:
            Mensagem atualizada no formato de dicionário.

        Raises:
            Outbox.DoesNotExist: Quando a mensagem pendente não existe.
        """
        quantidade = self.gerenciador.filter(
            transaction_id=transaction_id,
            situacao=SituacaoOutbox.PENDENTE,
        ).update(
            tentativas=models.F("tentativas") + 1,
            proxima_tentativa_em=proxima_tentativa_em,
            ultimo_erro=ultimo_erro,
            publicado_em=None,
        )
        self._exigir_atualizacao(quantidade)
        return self._obter_dados(transaction_id)

    def _obter_dados(self, transaction_id: UUID) -> dict[str, object]:
        """Obtém uma mensagem pelo identificador transacional.

        Args:
            transaction_id: Identificador imutável da mensagem.

        Returns:
            Mensagem persistida no formato de dicionário.

        Raises:
            Outbox.DoesNotExist: Quando a mensagem não existe.
        """
        mensagem = self.gerenciador.values().get(transaction_id=transaction_id)
        return cast(dict[str, object], mensagem)

    @staticmethod
    def _exigir_atualizacao(quantidade: int) -> None:
        """Exige que uma mensagem pendente tenha sido atualizada.

        Args:
            quantidade: Número de linhas modificadas pela operação.

        Raises:
            Outbox.DoesNotExist: Quando nenhuma linha foi modificada.
        """
        if quantidade == 0:
            raise Outbox.DoesNotExist(
                "A mensagem pendente da outbox não foi encontrada."
            )
