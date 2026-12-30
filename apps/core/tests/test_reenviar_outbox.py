"""Testes do comando e da tarefa de reenvio da Outbox."""

from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.core.mensageria.excecoes import MensageriaError
from apps.core.mensageria.publicacao_outbox import publicar_outbox_apos_commit
from apps.core.models import AcaoOutbox, Outbox, SituacaoOutbox
from apps.core.repository import RepositorioOutbox
from apps.core.tasks import reenviar_mensagem_outbox, reenviar_outbox


@override_settings(
    CELERY_BROKER_URL="memory://", OUTBOX_PUBLICATION_ENABLED=True
)
@patch("apps.core.tasks.reenviar_outbox.delay")
class TestComandoReenvio(SimpleTestCase):
    """Verifica o envio da tarefa pelo comando administrativo."""

    def test_padroes_e_identificador(self, enviar: MagicMock) -> None:
        """Enfileira o lote padrão e informa o ID da tarefa."""
        enviar.return_value.id = "id-tarefa"
        saida = StringIO()
        call_command("reenviar_outbox", stdout=saida)
        enviar.assert_called_once_with(30, 100)
        self.assertIn("id-tarefa", saida.getvalue())

    def test_parametros(self, enviar: MagicMock) -> None:
        """Encaminha o tempo de espera e o limite informados pelo operador."""
        call_command(
            "reenviar_outbox", "--pendentes-ha-minutos", "60", "--limite", "5"
        )
        enviar.assert_called_once_with(60, 5)

    def test_recusa_parametros_invalidos(self, enviar: MagicMock) -> None:
        """Recusa valores não positivos antes de acessar o broker."""
        for opcao in ("--pendentes-ha-minutos", "--limite"):
            with self.assertRaises(CommandError):
                call_command("reenviar_outbox", opcao, "0")
        enviar.assert_not_called()

    @override_settings(OUTBOX_PUBLICATION_ENABLED=False)
    def test_publicacao_desabilitada(self, enviar: MagicMock) -> None:
        """Impede o envio quando a publicação está desabilitada."""
        with self.assertRaises(CommandError):
            call_command("reenviar_outbox")
        enviar.assert_not_called()

    @override_settings(CELERY_BROKER_URL="")
    def test_sem_broker(self, enviar: MagicMock) -> None:
        """Recusa o envio sem configuração do broker do Celery."""
        with self.assertRaises(CommandError):
            call_command("reenviar_outbox")
        enviar.assert_not_called()

    def test_falha_no_envio(self, enviar: MagicMock) -> None:
        """Informa a falha de enfileiramento sem expor a conexão."""
        enviar.side_effect = OperationalError("erro interno")
        with self.assertRaisesRegex(CommandError, "enfileirar"):
            call_command("reenviar_outbox")


@override_settings(
    CELERY_BROKER_URL="memory://", OUTBOX_PUBLICATION_ENABLED=True
)
@patch("apps.core.mensageria.publicacao_outbox.current_app.send_task")
@patch("apps.core.mensageria.publicacao_outbox.PublicadorRabbitMQ")
class TestReenvioOutbox(TestCase):
    """Verifica a seleção e a publicação de mensagens pelo worker."""

    def setUp(self) -> None:
        """Fixa o instante de referência para avaliar a idade do lote."""
        self.agora = timezone.now()
        relogio = patch("django.utils.timezone.now", return_value=self.agora)
        relogio.start()
        self.addCleanup(relogio.stop)

    def _mensagem(
        self, minutos: int, proxima: datetime | None = None
    ) -> Outbox:
        """Cria uma mensagem pendente com idade em minutos.

        Args:
            minutos: Tempo desde a criação da mensagem.
            proxima: Data da próxima tentativa ou None para envio imediato.

        Returns:
            Mensagem persistida no banco de testes.
        """
        return Outbox.objects.create(
            tabela="evento",
            registro_id=minutos,
            codigo_uuid=uuid4(),
            acao=AcaoOutbox.INSERIR,
            sequencia=1,
            payload={},
            criado_em=self.agora - timedelta(minutes=minutos),
            proxima_tentativa_em=proxima,
        )

    def test_filtra_antes_de_limitar(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Respeita a idade inclusiva, a ordem e a próxima tentativa."""
        self._mensagem(29)
        self._mensagem(70, self.agora + timedelta(minutes=1))
        primeira = self._mensagem(50, self.agora)
        segunda = self._mensagem(30)
        self._mensagem(40)
        publicar = cliente.return_value.publicar_transaction_id
        reenviar_outbox.run(30, 1)
        publicar.assert_called_once_with(primeira.transaction_id)
        reenviar_outbox.run(30, 10)
        self.assertEqual(publicar.call_count, 3)
        publicar.assert_called_with(segunda.transaction_id)
        self.assertEqual(
            Outbox.objects.filter(situacao=SituacaoOutbox.PUBLICADA).count(),
            3,
        )
        enviar.assert_not_called()

    def test_falha_em_uma_mensagem(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Registra a falha e continua o lote com a mensagem seguinte."""
        falha = self._mensagem(60)
        sucesso = self._mensagem(45)
        cliente.return_value.publicar_transaction_id.side_effect = [
            MensageriaError("Indisponível"),
            None,
        ]
        with self.captureOnCommitCallbacks(execute=True):
            reenviar_outbox.run(30, 100)
        falha.refresh_from_db()
        sucesso.refresh_from_db()
        self.assertEqual(falha.situacao, SituacaoOutbox.PENDENTE)
        self.assertEqual(falha.tentativas, 1)
        self.assertEqual(sucesso.situacao, SituacaoOutbox.PUBLICADA)
        enviar.assert_called_once_with(
            "apps.core.tasks.reenviar_mensagem_outbox",
            args=[str(falha.transaction_id), 1],
            countdown=60,
            retry=False,
        )

    def test_ja_publicada_na_selecao(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Ignora uma mensagem publicada entre a seleção e a trava."""
        mensagem = self._mensagem(60)
        reenviar_outbox.run(30, 100)
        with patch(
            "apps.core.repository.RepositorioOutbox.listar_ids_para_reenvio",
            return_value=[mensagem.transaction_id],
        ):
            reenviar_outbox.run(30, 100)
        cliente.return_value.publicar_transaction_id.assert_called_once()
        enviar.assert_not_called()

    def test_lote_vazio(self, cliente: MagicMock, enviar: MagicMock) -> None:
        """Encerra sem publicar quando não há mensagens elegíveis."""
        reenviar_outbox.run(30, 100)
        cliente.assert_not_called()
        enviar.assert_not_called()

    def test_reenvio_apos_commit(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Agenda uma tarefa por falha e publica o identificador original."""
        mensagem = self._mensagem(0)
        publicar = cliente.return_value.publicar_transaction_id
        publicar.side_effect = [MensageriaError("Indisponível"), None]
        with self.captureOnCommitCallbacks(execute=True):
            publicar_outbox_apos_commit(
                mensagem.transaction_id, RepositorioOutbox()
            )
            enviar.assert_not_called()
        enviar.assert_called_once()
        argumentos = enviar.call_args.kwargs["args"]
        self.assertEqual(argumentos, [str(mensagem.transaction_id), 1])
        reenviar_mensagem_outbox.run(*argumentos)
        reenviar_mensagem_outbox.run(*argumentos)
        mensagem.refresh_from_db()
        self.assertEqual(mensagem.situacao, SituacaoOutbox.PUBLICADA)
        self.assertEqual(publicar.call_count, 2)
        publicar.assert_called_with(mensagem.transaction_id)

    def test_limite_e_tarefa_antiga(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Limita o reenvio e descarta tarefas de falhas anteriores."""
        mensagem = self._mensagem(0)
        publicar = cliente.return_value.publicar_transaction_id
        publicar.side_effect = MensageriaError("Indisponível")
        with self.captureOnCommitCallbacks(execute=True):
            publicar_outbox_apos_commit(
                mensagem.transaction_id, RepositorioOutbox()
            )
        for tentativa in (1, 2, 3):
            with (
                self.captureOnCommitCallbacks(execute=True),
                self.assertRaises(MensageriaError),
            ):
                reenviar_mensagem_outbox.run(
                    str(mensagem.transaction_id), tentativa
                )
            reenviar_mensagem_outbox.run(str(mensagem.transaction_id), 1)
        mensagem.refresh_from_db()
        self.assertEqual(mensagem.situacao, SituacaoOutbox.PENDENTE)
        self.assertEqual(mensagem.tentativas, 4)
        self.assertEqual(publicar.call_count, 4)
        self.assertEqual(
            [chamada.kwargs["countdown"] for chamada in enviar.call_args_list],
            [60, 120, 240],
        )

    def test_falha_no_keydb(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Mantém a pendência quando o Celery não aceita o agendamento."""
        mensagem = self._mensagem(0)
        cliente.return_value.publicar_transaction_id.side_effect = (
            MensageriaError("Indisponível")
        )
        enviar.side_effect = OperationalError("Falha de conexão")
        with (
            self.assertLogs(
                "apps.core.mensageria.publicacao_outbox", level="WARNING"
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            publicar_outbox_apos_commit(
                mensagem.transaction_id, RepositorioOutbox()
            )
        mensagem.refresh_from_db()
        self.assertEqual(mensagem.situacao, SituacaoOutbox.PENDENTE)
        self.assertEqual(mensagem.tentativas, 1)

    @override_settings(CELERY_BROKER_URL="")
    def test_sem_broker_celery(
        self, cliente: MagicMock, enviar: MagicMock
    ) -> None:
        """Preserva a pendência sem recorrer ao broker padrão do Celery."""
        mensagem = self._mensagem(0)
        cliente.return_value.publicar_transaction_id.side_effect = (
            MensageriaError("Indisponível")
        )
        with self.captureOnCommitCallbacks(execute=True):
            publicar_outbox_apos_commit(
                mensagem.transaction_id, RepositorioOutbox()
            )
        enviar.assert_not_called()
        mensagem.refresh_from_db()
        self.assertEqual(mensagem.situacao, SituacaoOutbox.PENDENTE)
