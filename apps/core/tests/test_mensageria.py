"""Testes da infraestrutura compartilhada de mensageria."""

import json
from dataclasses import replace
from typing import TypedDict, Unpack, cast
from unittest.mock import MagicMock, patch
from uuid import UUID

import pika
from django.test import SimpleTestCase, override_settings

from apps.core.mensageria.configuracao import ConfiguracaoRabbitMQ
from apps.core.mensageria.excecoes import (
    ConfiguracaoMensageriaError,
    MensageriaError,
)
from apps.core.mensageria.publicador_rabbitmq import PublicadorRabbitMQ


class AlteracoesConfiguracao(TypedDict, total=False):
    """Define os valores substituíveis na configuração de teste."""

    url: str
    exchange: str
    tipo_exchange: str
    fila: str
    routing_key: str
    exchange_erros: str
    fila_erros: str
    routing_key_erros: str
    timeout_conexao: float
    timeout_conexao_bloqueada: float
    heartbeat: int
    tentativas_publicacao: int
    atraso_inicial_retry: float
    atraso_maximo_retry: float
    certificado_ca: str


def criar_configuracao(
    **alteracoes: Unpack[AlteracoesConfiguracao],
) -> ConfiguracaoRabbitMQ:
    """Cria uma configuração válida para os testes.

    Args:
        alteracoes: Valores que substituem os padrões da configuração.

    Returns:
        Configuração sem acesso ao ambiente Django.
    """
    configuracao = ConfiguracaoRabbitMQ(
        url="amqp://usuario:senha@rabbitmq:5672/%2Ftestes",
        exchange="sme.sgp.calendario.integracao",
        tipo_exchange="direct",
        fila="sme.sgp.calendario.integrador.outbox",
        routing_key="calendario.outbox.disponivel",
        exchange_erros="sme.sgp.calendario.erros",
        fila_erros="sme.sgp.calendario.integrador.outbox.dlq",
        routing_key_erros="calendario.outbox.erro",
        timeout_conexao=5.0,
        timeout_conexao_bloqueada=10.0,
        heartbeat=60,
        tentativas_publicacao=3,
        atraso_inicial_retry=0.2,
        atraso_maximo_retry=1.0,
        certificado_ca="",
    )
    return cast(ConfiguracaoRabbitMQ, replace(configuracao, **alteracoes))


@override_settings(
    RABBITMQ_URL="amqp://usuario:senha@rabbitmq:5672/%2Ftestes",
    RABBITMQ_EXCHANGE="sme.sgp.calendario.integracao",
    RABBITMQ_EXCHANGE_TYPE="direct",
    RABBITMQ_QUEUE="sme.sgp.calendario.integrador.outbox",
    RABBITMQ_ROUTING_KEY="calendario.outbox.disponivel",
    RABBITMQ_DEAD_LETTER_EXCHANGE="sme.sgp.calendario.erros",
    RABBITMQ_DEAD_LETTER_QUEUE="sme.sgp.calendario.integrador.outbox.dlq",
    RABBITMQ_DEAD_LETTER_ROUTING_KEY="calendario.outbox.erro",
    RABBITMQ_CONNECTION_TIMEOUT=5.0,
    RABBITMQ_BLOCKED_CONNECTION_TIMEOUT=10.0,
    RABBITMQ_HEARTBEAT=60,
    RABBITMQ_PUBLICATION_ATTEMPTS=3,
    RABBITMQ_RETRY_INITIAL_DELAY=0.2,
    RABBITMQ_RETRY_MAX_DELAY=1.0,
    RABBITMQ_CA_CERTIFICATE="",
)
class ConfiguracaoRabbitMQTest(SimpleTestCase):
    """Valida a leitura e as restrições da configuração RabbitMQ."""

    def test_le_configuracao_do_django(self) -> None:
        """Obtém topologia, conexão e retry das configurações Django."""
        configuracao = ConfiguracaoRabbitMQ.das_configuracoes_django()

        self.assertEqual(configuracao.tipo_exchange, "direct")
        self.assertEqual(
            configuracao.routing_key, "calendario.outbox.disponivel"
        )
        self.assertEqual(configuracao.tentativas_publicacao, 3)

    @override_settings(RABBITMQ_URL="")
    def test_recusa_url_ausente(self) -> None:
        """Impede a criação do publicador sem URL do broker."""
        with self.assertRaises(ConfiguracaoMensageriaError):
            ConfiguracaoRabbitMQ.das_configuracoes_django()

    def test_recusa_numero_de_tentativas_invalido(self) -> None:
        """Exige ao menos uma tentativa de publicação."""
        configuracao = criar_configuracao(tentativas_publicacao=0)

        with self.assertRaises(ConfiguracaoMensageriaError):
            configuracao.validar()


class PublicadorRabbitMQTest(SimpleTestCase):
    """Valida serialização, topologia, confirmação e retry."""

    transaction_id = UUID("12345678-1234-5678-1234-567812345678")

    def setUp(self) -> None:
        """Prepara uma conexão e um canal confirmados por padrão."""
        self.canal = MagicMock()
        self.canal.basic_publish.return_value = True
        self.conexao = MagicMock()
        self.conexao.channel.return_value = self.canal
        self.conexao.is_open = True
        self.fabrica_conexao = MagicMock(return_value=self.conexao)

    def criar_publicador(
        self, **configuracao: Unpack[AlteracoesConfiguracao]
    ) -> PublicadorRabbitMQ:
        """Cria um publicador com dependências controladas.

        Args:
            configuracao: Valores alterados na configuração padrão.

        Returns:
            Publicador que não acessa um broker real.
        """
        return PublicadorRabbitMQ(
            configuracao=criar_configuracao(**configuracao),
            fabrica_conexao=self.fabrica_conexao,
            aguardar=MagicMock(),
            gerar_jitter=lambda inicio, fim: fim,
        )

    def test_publica_transaction_id_em_json_persistente(self) -> None:
        """Envia somente o transaction_id em JSON UTF-8 persistente."""
        publicador = self.criar_publicador()

        publicador.publicar_transaction_id(self.transaction_id)

        argumentos = self.canal.basic_publish.call_args.kwargs
        self.assertEqual(
            json.loads(argumentos["body"]),
            {"transaction_id": str(self.transaction_id)},
        )
        self.assertEqual(argumentos["exchange"], criar_configuracao().exchange)
        self.assertEqual(
            argumentos["routing_key"], criar_configuracao().routing_key
        )
        self.assertTrue(argumentos["mandatory"])
        self.assertEqual(
            argumentos["properties"].content_type, "application/json"
        )
        self.assertEqual(
            argumentos["properties"].delivery_mode,
            pika.DeliveryMode.Persistent,
        )
        self.canal.confirm_delivery.assert_called_once_with()
        self.conexao.close.assert_called_once_with()

    def test_declara_topologia_duravel_com_fila_de_erros(self) -> None:
        """Declara exchanges, filas e bindings duráveis antes de publicar."""
        configuracao = criar_configuracao()

        self.criar_publicador().publicar_transaction_id(self.transaction_id)

        self.canal.exchange_declare.assert_any_call(
            exchange=configuracao.exchange,
            exchange_type="direct",
            durable=True,
        )
        self.canal.queue_declare.assert_any_call(
            queue=configuracao.fila,
            durable=True,
            arguments={
                "x-dead-letter-exchange": configuracao.exchange_erros,
                "x-dead-letter-routing-key": configuracao.routing_key_erros,
            },
        )
        self.canal.queue_bind.assert_any_call(
            queue=configuracao.fila,
            exchange=configuracao.exchange,
            routing_key=configuracao.routing_key,
        )
        self.canal.queue_bind.assert_any_call(
            queue=configuracao.fila_erros,
            exchange=configuracao.exchange_erros,
            routing_key=configuracao.routing_key_erros,
        )

    def test_repete_erro_transitorio_ate_confirmar(self) -> None:
        """Refaz conexão com backoff quando o broker fica indisponível."""
        espera = MagicMock()
        self.fabrica_conexao.side_effect = [
            OSError("indisponível"),
            self.conexao,
        ]
        publicador = PublicadorRabbitMQ(
            configuracao=criar_configuracao(),
            fabrica_conexao=self.fabrica_conexao,
            aguardar=espera,
            gerar_jitter=lambda inicio, fim: fim,
        )

        publicador.publicar_transaction_id(self.transaction_id)

        self.assertEqual(self.fabrica_conexao.call_count, 2)
        espera.assert_called_once_with(0.2)

    def test_informa_erro_apos_esgotar_tentativas(self) -> None:
        """Falha de modo controlado quando o broker segue indisponível."""
        self.fabrica_conexao.side_effect = OSError("indisponível")
        publicador = self.criar_publicador(tentativas_publicacao=2)

        with self.assertRaises(MensageriaError):
            publicador.publicar_transaction_id(self.transaction_id)

        self.assertEqual(self.fabrica_conexao.call_count, 2)

    def test_recusa_confirmacao_negativa_sem_repetir(self) -> None:
        """Trata confirmação negativa como publicação rejeitada."""
        self.canal.basic_publish.side_effect = pika.exceptions.NackError([])
        publicador = self.criar_publicador()

        with self.assertRaises(MensageriaError):
            publicador.publicar_transaction_id(self.transaction_id)

        self.fabrica_conexao.assert_called_once()
        self.conexao.close.assert_called_once_with()

    @patch(
        "apps.core.mensageria.publicador_rabbitmq.ssl.create_default_context"
    )
    @patch("apps.core.mensageria.publicador_rabbitmq.pika.SSLOptions")
    @patch("apps.core.mensageria.publicador_rabbitmq.pika.URLParameters")
    def test_amqps_valida_certificado_e_host(
        self,
        criar_parametros: MagicMock,
        criar_opcoes_ssl: MagicMock,
        criar_contexto: MagicMock,
    ) -> None:
        """Usa a CA informada e valida o hostname em conexões TLS."""
        parametros = MagicMock()
        criar_parametros.return_value = parametros
        contexto = MagicMock()
        criar_contexto.return_value = contexto
        opcoes_ssl = MagicMock()
        criar_opcoes_ssl.return_value = opcoes_ssl
        publicador = self.criar_publicador(
            url="amqps://usuario:senha@rabbit.exemplo:5671/%2Fprod",
            certificado_ca="/certificados/ca.pem",
        )

        publicador.publicar_transaction_id(self.transaction_id)

        criar_contexto.assert_called_once_with(cafile="/certificados/ca.pem")
        criar_opcoes_ssl.assert_called_once_with(contexto, "rabbit.exemplo")
        self.assertIs(parametros.ssl_options, opcoes_ssl)
