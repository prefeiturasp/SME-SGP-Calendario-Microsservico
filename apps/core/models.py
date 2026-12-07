"""Models compartilhados entre os apps."""

from uuid import uuid4

from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models.functions import Now
from django.utils import timezone

from apps.core.auditoria import SISTEMA, UsuarioAuditoria


class ModeloBase(models.Model):
    """Base das tabelas com as colunas de auditoria do SGP."""

    criado_em = models.DateTimeField(db_default=Now())
    criado_por = models.CharField(
        max_length=200, blank=True, null=True  # NOSONAR
    )
    criado_rf = models.CharField(
        max_length=100, blank=True, null=True  # NOSONAR
    )
    alterado_em = models.DateTimeField(null=True)
    alterado_por = models.CharField(
        max_length=200, blank=True, null=True  # NOSONAR
    )
    alterado_rf = models.CharField(
        max_length=100, blank=True, null=True  # NOSONAR
    )
    excluido = models.BooleanField(default=False, db_default=False)
    codigo_uuid = models.UUIDField(
        default=uuid4,
        db_default=RandomUUID(),
        unique=True,
    )

    class Meta:
        """Não cria tabela para a base."""

        abstract = True

    def marcar_criacao(self, usuario: UsuarioAuditoria = SISTEMA) -> None:
        """Preenche data e autor da criação, sem gravar no banco.

        Args:
            usuario: Quem criou o registro; sem usuário, vale o sistema.
        """
        self.criado_em = timezone.now()
        self.criado_por = usuario.nome
        self.criado_rf = usuario.rf

    def marcar_alteracao(self, usuario: UsuarioAuditoria = SISTEMA) -> None:
        """Preenche data e autor da alteração, sem gravar no banco.

        Args:
            usuario: Quem alterou o registro; sem usuário, vale o sistema.
        """
        self.alterado_em = timezone.now()
        self.alterado_por = usuario.nome
        self.alterado_rf = usuario.rf


class AcaoOutbox(models.TextChoices):
    """Ações de sincronização registradas na outbox."""

    INSERIR = "INSERIR", "Inserir"
    ALTERAR = "ALTERAR", "Alterar"
    EXCLUIR = "EXCLUIR", "Excluir"


class SituacaoOutbox(models.TextChoices):
    """Situações possíveis da publicação de uma mensagem."""

    PENDENTE = "PENDENTE", "Pendente"
    PUBLICADA = "PUBLICADA", "Publicada"


class Outbox(models.Model):
    """Mensagem imutável de sincronização com o sistema legado."""

    transaction_id = models.UUIDField(
        primary_key=True,
        default=uuid4,
        db_default=RandomUUID(),
        editable=False,
    )
    tabela = models.CharField(max_length=100)
    registro_id = models.BigIntegerField()
    codigo_uuid = models.UUIDField()
    acao = models.CharField(max_length=10, choices=AcaoOutbox.choices)
    sequencia = models.BigIntegerField(default=0, db_default=0)
    versao_payload = models.SmallIntegerField(default=1, db_default=1)
    payload = models.JSONField()
    situacao = models.CharField(
        max_length=20,
        choices=SituacaoOutbox.choices,
        default=SituacaoOutbox.PENDENTE,
        db_default=SituacaoOutbox.PENDENTE,
    )
    tentativas = models.IntegerField(default=0, db_default=0)
    proxima_tentativa_em = models.DateTimeField(null=True)
    criado_em = models.DateTimeField(db_default=Now())
    publicado_em = models.DateTimeField(null=True)
    ultimo_erro = models.TextField(blank=True, null=True)  # NOSONAR

    class Meta:
        """Define integridade e índices da tabela transacional."""

        db_table = "outbox"
        constraints = [
            models.UniqueConstraint(
                fields=["tabela", "registro_id", "sequencia"],
                name="uk_outbox_registro_sequencia",
            ),
            models.CheckConstraint(
                check=models.Q(acao__in=AcaoOutbox.values),
                name="chk_outbox_acao",
            ),
            models.CheckConstraint(
                check=models.Q(sequencia__gt=0),
                name="chk_outbox_sequencia",
            ),
            models.CheckConstraint(
                check=models.Q(versao_payload__gt=0),
                name="chk_outbox_versao_payload",
            ),
            models.CheckConstraint(
                check=models.Q(situacao__in=SituacaoOutbox.values),
                name="chk_outbox_situacao",
            ),
            models.CheckConstraint(
                check=models.Q(tentativas__gte=0),
                name="chk_outbox_tentativas",
            ),
            models.CheckConstraint(
                check=(
                    models.Q(
                        situacao=SituacaoOutbox.PENDENTE,
                        publicado_em__isnull=True,
                    )
                    | models.Q(
                        situacao=SituacaoOutbox.PUBLICADA,
                        publicado_em__isnull=False,
                        proxima_tentativa_em__isnull=True,
                        ultimo_erro__isnull=True,
                    )
                ),
                name="chk_outbox_publicacao",
            ),
        ]
        indexes = [
            models.Index(
                fields=["proxima_tentativa_em", "criado_em"],
                name="idx_outbox_pendentes",
                condition=models.Q(situacao=SituacaoOutbox.PENDENTE),
            ),
            models.Index(
                fields=["tabela", "codigo_uuid"],
                name="idx_outbox_codigo_uuid",
            ),
        ]
