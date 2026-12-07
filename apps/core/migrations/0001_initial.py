import django.contrib.postgres.functions
import django.db.models.functions.datetime
import uuid
from django.apps.registry import Apps
from django.db import migrations, models
from django.db.backends.base.schema import BaseDatabaseSchemaEditor


def criar_integridade_postgresql(
    apps: Apps,
    schema_editor: BaseDatabaseSchemaEditor,
) -> None:
    """Cria sequência, validação JSON e imutabilidade no PostgreSQL."""
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        """
        CREATE TABLE calendario.outbox_sequencia (
            tabela varchar(100) NOT NULL,
            registro_id bigint NOT NULL,
            ultima_sequencia bigint NOT NULL,
            atualizado_em timestamp with time zone
                DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT pk_outbox_sequencia
                PRIMARY KEY (tabela, registro_id),
            CONSTRAINT chk_outbox_sequencia_ultima
                CHECK (ultima_sequencia > 0)
        )
        """
    )
    schema_editor.execute(
        "ALTER TABLE calendario.outbox "
        "ADD CONSTRAINT chk_outbox_payload "
        "CHECK (jsonb_typeof(payload) = 'object')"
    )
    schema_editor.execute(
        """
        CREATE OR REPLACE FUNCTION calendario.definir_sequencia_outbox()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            INSERT INTO calendario.outbox_sequencia AS s (
                tabela,
                registro_id,
                ultima_sequencia
            )
            VALUES (
                NEW.tabela,
                NEW.registro_id,
                1
            )
            ON CONFLICT (tabela, registro_id)
            DO UPDATE SET
                ultima_sequencia = s.ultima_sequencia + 1,
                atualizado_em = CURRENT_TIMESTAMP
            RETURNING s.ultima_sequencia
            INTO NEW.sequencia;
            RETURN NEW;
        END
        $$
        """
    )
    schema_editor.execute(
        """
        CREATE TRIGGER trg_outbox_sequencia
        BEFORE INSERT ON calendario.outbox
        FOR EACH ROW
        EXECUTE FUNCTION calendario.definir_sequencia_outbox()
        """
    )
    schema_editor.execute(
        """
        CREATE OR REPLACE FUNCTION
            calendario.impedir_alteracao_conteudo_outbox()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NEW.transaction_id IS DISTINCT FROM OLD.transaction_id
                OR NEW.tabela IS DISTINCT FROM OLD.tabela
                OR NEW.registro_id IS DISTINCT FROM OLD.registro_id
                OR NEW.codigo_uuid IS DISTINCT FROM OLD.codigo_uuid
                OR NEW.acao IS DISTINCT FROM OLD.acao
                OR NEW.sequencia IS DISTINCT FROM OLD.sequencia
                OR NEW.versao_payload IS DISTINCT FROM OLD.versao_payload
                OR NEW.payload IS DISTINCT FROM OLD.payload
                OR NEW.criado_em IS DISTINCT FROM OLD.criado_em
            THEN
                RAISE EXCEPTION
                    'O conteúdo de um registro da outbox é imutável'
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END
        $$
        """
    )
    schema_editor.execute(
        """
        CREATE TRIGGER trg_outbox_conteudo_imutavel
        BEFORE UPDATE ON calendario.outbox
        FOR EACH ROW
        EXECUTE FUNCTION calendario.impedir_alteracao_conteudo_outbox()
        """
    )


def remover_integridade_postgresql(
    apps: Apps,
    schema_editor: BaseDatabaseSchemaEditor,
) -> None:
    """Remove os objetos PostgreSQL criados fora do estado do Django."""
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        "DROP TRIGGER IF EXISTS trg_outbox_conteudo_imutavel "
        "ON calendario.outbox"
    )
    schema_editor.execute(
        "DROP TRIGGER IF EXISTS trg_outbox_sequencia ON calendario.outbox"
    )
    schema_editor.execute(
        "DROP FUNCTION IF EXISTS "
        "calendario.impedir_alteracao_conteudo_outbox()"
    )
    schema_editor.execute(
        "DROP FUNCTION IF EXISTS calendario.definir_sequencia_outbox()"
    )
    schema_editor.execute(
        "ALTER TABLE calendario.outbox "
        "DROP CONSTRAINT IF EXISTS chk_outbox_payload"
    )
    schema_editor.execute("DROP TABLE IF EXISTS calendario.outbox_sequencia")


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Outbox",
            fields=[
                (
                    "transaction_id",
                    models.UUIDField(
                        db_default=django.contrib.postgres.functions.RandomUUID(),
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("tabela", models.CharField(max_length=100)),
                ("registro_id", models.BigIntegerField()),
                ("codigo_uuid", models.UUIDField()),
                (
                    "acao",
                    models.CharField(
                        choices=[
                            ("INSERIR", "Inserir"),
                            ("ALTERAR", "Alterar"),
                            ("EXCLUIR", "Excluir"),
                        ],
                        max_length=10,
                    ),
                ),
                (
                    "sequencia",
                    models.BigIntegerField(db_default=0, default=0),
                ),
                (
                    "versao_payload",
                    models.SmallIntegerField(db_default=1, default=1),
                ),
                ("payload", models.JSONField()),
                (
                    "situacao",
                    models.CharField(
                        choices=[
                            ("PENDENTE", "Pendente"),
                            ("PUBLICADA", "Publicada"),
                        ],
                        db_default="PENDENTE",
                        default="PENDENTE",
                        max_length=20,
                    ),
                ),
                ("tentativas", models.IntegerField(db_default=0, default=0)),
                ("proxima_tentativa_em", models.DateTimeField(null=True)),
                (
                    "criado_em",
                    models.DateTimeField(
                        db_default=django.db.models.functions.datetime.Now()
                    ),
                ),
                ("publicado_em", models.DateTimeField(null=True)),
                ("ultimo_erro", models.TextField(blank=True, null=True)),
            ],
            options={
                "db_table": "outbox",
                "indexes": [
                    models.Index(
                        condition=models.Q(("situacao", "PENDENTE")),
                        fields=["proxima_tentativa_em", "criado_em"],
                        name="idx_outbox_pendentes",
                    ),
                    models.Index(
                        fields=["tabela", "codigo_uuid"],
                        name="idx_outbox_codigo_uuid",
                    ),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("tabela", "registro_id", "sequencia"),
                        name="uk_outbox_registro_sequencia",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("acao__in", ["INSERIR", "ALTERAR", "EXCLUIR"])
                        ),
                        name="chk_outbox_acao",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("sequencia__gt", 0)),
                        name="chk_outbox_sequencia",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("versao_payload__gt", 0)),
                        name="chk_outbox_versao_payload",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("situacao__in", ["PENDENTE", "PUBLICADA"])
                        ),
                        name="chk_outbox_situacao",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("tentativas__gte", 0)),
                        name="chk_outbox_tentativas",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("publicado_em__isnull", True),
                                ("situacao", "PENDENTE"),
                            ),
                            models.Q(
                                ("proxima_tentativa_em__isnull", True),
                                ("publicado_em__isnull", False),
                                ("situacao", "PUBLICADA"),
                                ("ultimo_erro__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="chk_outbox_publicacao",
                    ),
                ],
            },
        ),
        migrations.RunPython(
            criar_integridade_postgresql,
            remover_integridade_postgresql,
        ),
    ]
