"""Publicador RabbitMQ do identificador da outbox."""

import json
import random
import ssl
import time
from collections.abc import Callable
from urllib.parse import urlparse
from uuid import UUID

import pika
from pika.adapters.blocking_connection import (
    BlockingChannel,
    BlockingConnection,
)
from pika.exceptions import (
    AMQPConnectionError,
    ConnectionBlockedTimeout,
    ConnectionWrongStateError,
    NackError,
    StreamLostError,
    UnroutableError,
)

from apps.core.mensageria.configuracao import ConfiguracaoRabbitMQ
from apps.core.mensageria.excecoes import MensageriaError

FabricaConexao = Callable[[pika.URLParameters], BlockingConnection]


class PublicadorRabbitMQ:
    """Publica mensagens persistentes com confirmação do RabbitMQ."""

    def __init__(
        self,
        configuracao: ConfiguracaoRabbitMQ | None = None,
        fabrica_conexao: FabricaConexao = pika.BlockingConnection,
        aguardar: Callable[[float], None] = time.sleep,
        gerar_jitter: Callable[[float, float], float] = random.uniform,
    ) -> None:
        """Configura o publicador e suas dependências substituíveis.

        Args:
            configuracao: Parâmetros do broker e da política de publicação.
            fabrica_conexao: Função que abre uma conexão bloqueante.
            aguardar: Função usada entre tentativas transitórias.
            gerar_jitter: Função que distribui o atraso entre tentativas.
        """
        self.configuracao = (
            configuracao or ConfiguracaoRabbitMQ.das_configuracoes_django()
        )
        self.configuracao.validar()
        self._fabrica_conexao = fabrica_conexao
        self._aguardar = aguardar
        self._gerar_jitter = gerar_jitter

    def publicar_transaction_id(self, transaction_id: UUID) -> None:
        """Publica somente o identificador da transação em formato JSON.

        Args:
            transaction_id: Identificador imutável do registro da outbox.

        Raises:
            MensageriaError: Quando o broker não confirma a publicação após
                todas as tentativas configuradas.
        """
        corpo = json.dumps(
            {"transaction_id": str(transaction_id)},
            separators=(",", ":"),
        ).encode("utf-8")
        ultimo_erro: Exception | None = None

        quantidade = self.configuracao.tentativas_publicacao
        for tentativa in range(1, quantidade + 1):
            try:
                self._publicar(corpo)
                return
            except (NackError, UnroutableError) as erro:
                raise MensageriaError(
                    "O broker rejeitou ou não roteou a publicação."
                ) from erro
            except (
                AMQPConnectionError,
                ConnectionBlockedTimeout,
                ConnectionWrongStateError,
                StreamLostError,
                OSError,
            ) as erro:
                ultimo_erro = erro
                if tentativa < quantidade:
                    self._aguardar(self._calcular_atraso(tentativa))

        raise MensageriaError(
            "O RabbitMQ não confirmou a publicação do transaction_id."
        ) from ultimo_erro

    def _publicar(self, corpo: bytes) -> None:
        """Publica uma mensagem persistente e exige confirmação do broker.

        Args:
            corpo: Conteúdo da mensagem codificado em UTF-8.

        Raises:
            NackError: Quando o broker rejeita a publicação.
            UnroutableError: Quando nenhuma fila recebe a mensagem.
        """
        parametros = self._criar_parametros_conexao()
        conexao = self._fabrica_conexao(parametros)
        try:
            canal = conexao.channel()
            self._declarar_topologia(canal)
            canal.confirm_delivery()
            canal.basic_publish(
                exchange=self.configuracao.exchange,
                routing_key=self.configuracao.routing_key,
                body=corpo,
                properties=pika.BasicProperties(
                    content_type="application/json",
                    content_encoding="utf-8",
                    delivery_mode=pika.DeliveryMode.Persistent,
                ),
                mandatory=True,
            )
        finally:
            if conexao.is_open:
                conexao.close()

    def _declarar_topologia(self, canal: BlockingChannel) -> None:
        """Garante a existência dos exchanges, filas e vínculos.

        Args:
            canal: Canal aberto usado para declarar a topologia durável.
        """
        canal.exchange_declare(
            exchange=self.configuracao.exchange,
            exchange_type=self.configuracao.tipo_exchange,
            durable=True,
        )
        canal.exchange_declare(
            exchange=self.configuracao.exchange_erros,
            exchange_type="direct",
            durable=True,
        )
        canal.queue_declare(
            queue=self.configuracao.fila,
            durable=True,
            arguments={
                "x-dead-letter-exchange": self.configuracao.exchange_erros,
                "x-dead-letter-routing-key": (
                    self.configuracao.routing_key_erros
                ),
            },
        )
        canal.queue_bind(
            queue=self.configuracao.fila,
            exchange=self.configuracao.exchange,
            routing_key=self.configuracao.routing_key,
        )
        canal.queue_declare(queue=self.configuracao.fila_erros, durable=True)
        canal.queue_bind(
            queue=self.configuracao.fila_erros,
            exchange=self.configuracao.exchange_erros,
            routing_key=self.configuracao.routing_key_erros,
        )

    def _criar_parametros_conexao(self) -> pika.URLParameters:
        """Monta os parâmetros de conexão, incluindo TLS quando necessário.

        Returns:
            Parâmetros compatíveis com a conexão bloqueante do Pika.
        """
        parametros = pika.URLParameters(self.configuracao.url)
        parametros.socket_timeout = self.configuracao.timeout_conexao
        parametros.blocked_connection_timeout = (
            self.configuracao.timeout_conexao_bloqueada
        )
        parametros.heartbeat = self.configuracao.heartbeat
        parametros.connection_attempts = 1

        url = urlparse(self.configuracao.url)
        if url.scheme == "amqps":
            contexto = ssl.create_default_context(
                cafile=self.configuracao.certificado_ca or None
            )
            parametros.ssl_options = pika.SSLOptions(
                contexto, url.hostname or ""
            )
        return parametros

    def _calcular_atraso(self, tentativa: int) -> float:
        """Calcula o atraso exponencial com jitter para uma nova tentativa.

        Args:
            tentativa: Número da tentativa concluída, iniciado em um.

        Returns:
            Tempo de espera em segundos, limitado pela configuração máxima.
        """
        limite = min(
            self.configuracao.atraso_inicial_retry * 2 ** (tentativa - 1),
            self.configuracao.atraso_maximo_retry,
        )
        return self._gerar_jitter(0, limite)
