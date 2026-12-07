"""Testes da publicação das mensagens persistidas na outbox."""

from unittest.mock import MagicMock, patch
from uuid import UUID

from django.db import transaction
from django.test import SimpleTestCase, TestCase, override_settings

from apps.core.mensageria.excecoes import MensageriaError
from apps.core.mensageria.publicacao_outbox import (
    publicar_outbox,
    publicar_outbox_apos_commit,
)
from apps.core.repository import RepositorioOutbox

TRANSACTION_ID = UUID("12345678-1234-5678-1234-567812345678")


class PublicarOutboxTest(SimpleTestCase):
    """Valida a publicação e a transição da mensagem."""

    def setUp(self) -> None:
        """Configura dependências isoladas da publicação."""
        self.publicador = MagicMock()
        self.repositorio = MagicMock(spec=RepositorioOutbox)

    def test_marca_mensagem_publicada_apos_confirmacao(self) -> None:
        """Marca sucesso somente depois da confirmação do broker."""
        publicar_outbox(
            TRANSACTION_ID,
            self.repositorio,
            self.publicador,
        )

        self.publicador.publicar_transaction_id.assert_called_once_with(
            TRANSACTION_ID
        )
        self.repositorio.marcar_publicada.assert_called_once_with(
            TRANSACTION_ID
        )
        self.repositorio.registrar_falha.assert_not_called()

    def test_mantem_pendente_e_registra_falha_do_broker(self) -> None:
        """Registra a tentativa sem propagar a indisponibilidade do broker."""
        self.publicador.publicar_transaction_id.side_effect = MensageriaError(
            "RabbitMQ indisponível"
        )

        publicar_outbox(
            TRANSACTION_ID,
            self.repositorio,
            self.publicador,
        )

        self.repositorio.registrar_falha.assert_called_once_with(
            TRANSACTION_ID,
            "RabbitMQ indisponível",
            None,
        )
        self.repositorio.marcar_publicada.assert_not_called()


class PublicarOutboxAposCommitTest(TestCase):
    """Valida o vínculo da publicação com o commit externo."""

    def setUp(self) -> None:
        """Configura a persistência isolada da situação da mensagem."""
        self.repositorio = MagicMock(spec=RepositorioOutbox)

    @override_settings(OUTBOX_PUBLICATION_ENABLED=True)
    @patch("apps.core.mensageria.publicacao_outbox.publicar_outbox")
    def test_publica_somente_depois_do_commit(
        self, publicar: MagicMock
    ) -> None:
        """Executa a publicação somente ao confirmar a transação."""
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            publicar_outbox_apos_commit(TRANSACTION_ID, self.repositorio)
            publicar.assert_not_called()

        self.assertEqual(len(callbacks), 1)
        callbacks[0]()
        publicar.assert_called_once_with(TRANSACTION_ID, self.repositorio)

    @override_settings(OUTBOX_PUBLICATION_ENABLED=True)
    @patch("apps.core.mensageria.publicacao_outbox.publicar_outbox")
    def test_rollback_descarta_publicacao(self, publicar: MagicMock) -> None:
        """Descarta o callback quando a transação é revertida."""
        with (
            self.captureOnCommitCallbacks(execute=False) as callbacks,
            self.assertRaises(RuntimeError),
            transaction.atomic(),
        ):
            publicar_outbox_apos_commit(TRANSACTION_ID, self.repositorio)
            raise RuntimeError("rollback")

        self.assertEqual(callbacks, [])
        publicar.assert_not_called()

    @override_settings(OUTBOX_PUBLICATION_ENABLED=False)
    def test_configuracao_desabilita_agendamento(self) -> None:
        """Não registra callback quando a publicação está desabilitada."""
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            publicar_outbox_apos_commit(TRANSACTION_ID, self.repositorio)

        self.assertEqual(callbacks, [])
