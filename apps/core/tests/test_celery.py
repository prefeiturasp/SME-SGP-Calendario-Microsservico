"""Testes da configuração do Celery."""

from django.conf import settings
from django.test import SimpleTestCase

from config import celery_app


class TestConfiguracaoCelery(SimpleTestCase):
    """Confere a integração do Celery com as configurações do Django."""

    def test_carrega_configuracoes_do_django(self) -> None:
        """Usa broker, serialização e fuso definidos no settings."""
        self.assertTrue(hasattr(settings, "CELERY_BROKER_URL"))
        self.assertTrue(hasattr(settings, "KEYDB_URL"))
        self.assertEqual(celery_app.conf.task_serializer, "json")
        self.assertEqual(celery_app.conf.accept_content, ["json"])
        self.assertEqual(celery_app.conf.timezone, "America/Sao_Paulo")
        self.assertTrue(celery_app.conf.task_ignore_result)

    def test_habilita_eventos_para_o_flower(self) -> None:
        """Publica eventos de tarefas e do worker para monitoramento."""
        self.assertTrue(celery_app.conf.task_send_sent_event)
        self.assertTrue(celery_app.conf.worker_send_task_events)
