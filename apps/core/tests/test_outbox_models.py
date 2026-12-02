"""Testes do model da outbox transacional."""

from unittest import skipUnless
from uuid import UUID

from django.contrib.postgres.functions import RandomUUID
from django.db import IntegrityError, connection, models, transaction
from django.db.models.functions import Now
from django.test import TestCase

from apps.core.models import AcaoOutbox, Outbox, SituacaoOutbox


class TestOutboxModel(TestCase):
    """Valida estrutura, defaults e integridade da outbox."""

    def test_mapeia_campos_e_defaults_da_tabela(self) -> None:
        """Mantém o contrato definido para a tabela outbox."""
        self.assertEqual(Outbox._meta.db_table, "outbox")
        transaction_id = Outbox._meta.get_field("transaction_id")
        codigo_uuid = Outbox._meta.get_field("codigo_uuid")
        criado_em = Outbox._meta.get_field("criado_em")

        self.assertIsInstance(transaction_id, models.UUIDField)
        self.assertTrue(transaction_id.primary_key)
        self.assertTrue(callable(transaction_id.default))
        self.assertIsInstance(transaction_id.db_default, RandomUUID)
        self.assertFalse(codigo_uuid.null)
        self.assertIsInstance(criado_em.db_default, Now)

    def test_cria_mensagem_pendente(self) -> None:
        """Inicia uma mensagem com versão um e nenhuma tentativa."""
        mensagem = Outbox.objects.create(
            tabela="tipo_calendario",
            registro_id=10,
            codigo_uuid=UUID("12345678-1234-5678-1234-567812345678"),
            acao=AcaoOutbox.INSERIR,
            sequencia=1,
            payload={"id": 10, "nome": "Calendário 2027"},
        )

        self.assertIsInstance(mensagem.transaction_id, UUID)
        self.assertEqual(mensagem.situacao, SituacaoOutbox.PENDENTE)
        self.assertEqual(mensagem.tentativas, 0)
        self.assertEqual(mensagem.versao_payload, 1)
        self.assertIsNotNone(mensagem.criado_em)

    def test_impede_sequencia_repetida_para_o_mesmo_registro(self) -> None:
        """Recusa duas mensagens com a mesma sequência por registro."""
        dados = {
            "tabela": "tipo_calendario",
            "registro_id": 10,
            "codigo_uuid": UUID("12345678-1234-5678-1234-567812345678"),
            "acao": AcaoOutbox.ALTERAR,
            "sequencia": 2,
            "payload": {"id": 10},
        }
        Outbox.objects.create(**dados)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Outbox.objects.create(**dados)

    def test_recusa_publicada_sem_data_de_publicacao(self) -> None:
        """Exige data de publicação quando a mensagem está publicada."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            Outbox.objects.create(
                tabela="evento",
                registro_id=20,
                codigo_uuid=UUID("12345678-1234-5678-1234-567812345678"),
                acao=AcaoOutbox.INSERIR,
                sequencia=1,
                situacao=SituacaoOutbox.PUBLICADA,
                payload={"id": 20},
            )

    @skipUnless(
        connection.vendor == "postgresql",
        "A imutabilidade é implementada por trigger PostgreSQL.",
    )
    def test_impede_alteracao_do_payload(self) -> None:
        """Recusa alteração do conteúdo imutável depois da inclusão."""
        mensagem = Outbox.objects.create(
            tabela="evento",
            registro_id=20,
            codigo_uuid=UUID("12345678-1234-5678-1234-567812345678"),
            acao=AcaoOutbox.ALTERAR,
            sequencia=1,
            payload={"id": 20, "nome": "Original"},
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Outbox.objects.filter(pk=mensagem.pk).update(
                payload={"id": 20, "nome": "Alterado"}
            )

    @skipUnless(
        connection.vendor == "postgresql",
        "A sequência é implementada por trigger PostgreSQL.",
    )
    def test_gera_sequencia_crescente_por_registro(self) -> None:
        """Numera alterações concorrentes sem reiniciar a sequência."""
        primeira = Outbox.objects.create(
            tabela="evento",
            registro_id=20,
            codigo_uuid=UUID("12345678-1234-5678-1234-567812345678"),
            acao=AcaoOutbox.INSERIR,
            payload={"id": 20, "nome": "Primeiro"},
        )
        segunda = Outbox.objects.create(
            tabela="evento",
            registro_id=20,
            codigo_uuid=UUID("12345678-1234-5678-1234-567812345678"),
            acao=AcaoOutbox.ALTERAR,
            payload={"id": 20, "nome": "Segundo"},
        )

        primeira.refresh_from_db()
        segunda.refresh_from_db()

        self.assertEqual(primeira.sequencia, 1)
        self.assertEqual(segunda.sequencia, 2)
