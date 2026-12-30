"""Operações de persistência compartilhadas entre os apps."""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from functools import cache
from typing import TypedDict, cast
from uuid import UUID

from django.core.exceptions import FieldDoesNotExist
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction
from django.utils import timezone

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.mensageria.publicacao_outbox import publicar_outbox_apos_commit
from apps.core.models import (
    AcaoOutbox,
    ModeloBase,
    Outbox,
    SituacaoOutbox,
)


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
        self.repositorio_outbox = RepositorioOutbox()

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
        with transaction.atomic():
            instancia = self.modelo(**dados)
            instancia.marcar_criacao(usuario)
            instancia.save()
            self.repositorio_outbox.inserir_registro(
                instancia,
                AcaoOutbox.INSERIR,
            )
            registro = self.obter_por_uuid(instancia.codigo_uuid)
        return registro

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
        with transaction.atomic():
            instancia = self.gerenciador.get(
                pk=identificador,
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
            self.repositorio_outbox.inserir_registro(
                instancia,
                AcaoOutbox.ALTERAR,
            )
            registro = self._obter_dados(instancia.pk)
        return registro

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
        with transaction.atomic():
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
            self.repositorio_outbox.inserir_registro(
                instancia,
                AcaoOutbox.ALTERAR,
            )
            registro = self.obter_por_uuid(codigo_uuid)
        return registro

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
        registros = self.gerenciador.filter(
            pk__in=identificadores,
            excluido=False,
        )
        return self._excluir_registros(registros, usuario)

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
        registros = self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid,
            excluido=False,
        )
        return self._excluir_registros(registros, usuario)

    def _excluir_registros(
        self,
        registros: models.QuerySet[ModeloT],
        usuario: UsuarioAuditoria,
    ) -> int:
        """Exclui registros e grava uma mensagem para cada alteração.

        Args:
            registros: Registros ativos selecionados para exclusão.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos.
        """
        with transaction.atomic():
            ordenacao = self.modelo._meta.pk.name
            instancias = list(
                registros.select_for_update().order_by(ordenacao)
            )
            identificadores = [instancia.pk for instancia in instancias]
            if identificadores:
                self.gerenciador.filter(pk__in=identificadores).update(
                    excluido=True,
                    alterado_em=timezone.now(),
                    alterado_por=usuario.nome,
                    alterado_rf=usuario.rf,
                )
            for instancia in instancias:
                self.repositorio_outbox.inserir_registro(
                    instancia,
                    AcaoOutbox.EXCLUIR,
                )
        return len(instancias)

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

    def inserir_registro(
        self,
        registro: models.Model,
        acao: AcaoOutbox,
    ) -> dict[str, object]:
        """Insere a mensagem com o estado completo de um registro.

        Args:
            registro: Instância persistida que originou a mensagem.
            acao: Operação realizada no registro.

        Returns:
            Mensagem persistida no formato de dicionário.

        Raises:
            ValueError: Quando o registro não possui ID ou UUID.
        """
        registro_id = registro.pk
        codigo_uuid = getattr(registro, "codigo_uuid", None)
        if registro_id is None or not isinstance(codigo_uuid, UUID):
            raise ValueError("O registro da outbox deve possuir ID e UUID.")
        modelo = type(registro)
        estado = self._obter_estado_payload(modelo, registro_id)
        payload = cast(
            dict[str, object],
            json.loads(json.dumps(estado, cls=DjangoJSONEncoder)),
        )
        dados: dict[str, object] = {
            "tabela": registro._meta.db_table,
            "registro_id": registro_id,
            "codigo_uuid": codigo_uuid,
            "acao": acao,
            "payload": payload,
        }
        mensagem = self.inserir(dados)
        transaction_id = cast(UUID, mensagem["transaction_id"])
        publicar_outbox_apos_commit(transaction_id, self)
        return mensagem

    @classmethod
    def _obter_estado_payload(
        cls,
        modelo: type[models.Model],
        registro_id: object,
    ) -> dict[str, object]:
        """Obtém o estado com ID e UUID nas chaves relacionadas.

        Args:
            modelo: Classe do registro que originou a mensagem.
            registro_id: Chave primária do registro.

        Returns:
            Estado persistido pronto para serialização no payload.
        """
        campos, relacionamentos = cls._campos_payload(modelo)
        consultas_relacionamentos = tuple(
            consulta for consulta, _ in relacionamentos
        )
        estado = cast(
            dict[str, object],
            modelo._default_manager.values(
                *campos,
                *consultas_relacionamentos,
            ).get(pk=registro_id),
        )
        for consulta, nome_uuid in relacionamentos:
            estado[nome_uuid] = estado.pop(consulta)
        return estado

    @staticmethod
    @cache
    def _campos_payload(
        modelo: type[models.Model],
    ) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]]:
        """Define os campos escalares e relacionamentos do payload.

        Args:
            modelo: Classe cujo estado será serializado.

        Returns:
            Campos diretos e mapeamentos de relacionamentos para UUID.
        """
        campos: list[str] = []
        relacionamentos: list[tuple[str, str]] = []
        for campo in modelo._meta.fields:
            modelo_relacionado = cast(
                type[models.Model] | None, campo.related_model
            )
            if (
                not (campo.many_to_one or campo.one_to_one)
                or modelo_relacionado is None
            ):
                campos.append(campo.attname)
                continue
            try:
                campo_uuid = modelo_relacionado._meta.get_field("codigo_uuid")
            except FieldDoesNotExist:
                campos.append(campo.attname)
                continue
            if not isinstance(campo_uuid, models.UUIDField):
                campos.append(campo.attname)
                continue
            relacionamentos.append(
                (
                    f"{campo.name}__codigo_uuid",
                    f"{campo.name}_codigo_uuid",
                )
            )
            campos.append(campo.attname)
        return tuple(campos), tuple(relacionamentos)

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
            self._pendentes_liberadas(instante)
            .order_by("criado_em", "transaction_id")
            .values()[:limite]
        )
        return cast(list[dict[str, object]], list(mensagens))

    def _pendentes_liberadas(
        self, instante: datetime
    ) -> models.QuerySet[Outbox]:
        """Filtra as mensagens pendentes disponíveis para publicação.

        Args:
            instante: Momento de referência para a próxima tentativa.

        Returns:
            Consulta de mensagens sem tentativa agendada ou com tentativa
            prevista para o instante informado ou antes dele.
        """
        return self.gerenciador.filter(
            models.Q(proxima_tentativa_em__isnull=True)
            | models.Q(proxima_tentativa_em__lte=instante),
            situacao=SituacaoOutbox.PENDENTE,
        )

    def listar_ids_para_reenvio(
        self, criado_ate: datetime, limite: int
    ) -> list[UUID]:
        """Seleciona os identificadores das pendências mais antigas.

        Args:
            criado_ate: Data de criação máxima, inclusive.
            limite: Número máximo de mensagens no lote.

        Returns:
            Identificadores em ordem de criação.
        """
        ids = (
            self._pendentes_liberadas(timezone.now())
            .filter(criado_em__lte=criado_ate)
            .order_by("criado_em", "transaction_id")
            .values_list("transaction_id", flat=True)[:limite]
        )
        return list(ids)

    def travar_para_reenvio(
        self, transaction_id: UUID, tentativas: int | None = None
    ) -> bool:
        """Reserva a pendência até o fim da transação de reenvio.

        Args:
            transaction_id: Identificador da mensagem selecionada.
            tentativas: Total de falhas esperado pelo reenvio automático.

        Returns:
            True se a mensagem continua liberada e a trava foi obtida.
        """
        pendentes = (
            self._pendentes_liberadas(timezone.now())
            .select_for_update(skip_locked=True)
            .filter(transaction_id=transaction_id)
        )
        if tentativas is not None:
            pendentes = pendentes.filter(tentativas=tentativas)
        return pendentes.exists()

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
