"""Configuração tipada da integração com RabbitMQ."""

from dataclasses import dataclass

from django.conf import settings

from apps.core.mensageria.excecoes import ConfiguracaoMensageriaError


@dataclass(frozen=True, slots=True)
class ConfiguracaoRabbitMQ:
    """Agrupa conexão, topologia e política de publicação."""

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

    @classmethod
    def das_configuracoes_django(cls) -> "ConfiguracaoRabbitMQ":
        """Obtém a configuração definida pelo ambiente Django.

        Returns:
            Configuração pronta para criar o cliente RabbitMQ.

        Raises:
            ConfiguracaoMensageriaError: Quando um valor obrigatório ou
                numérico não permite publicar com segurança.
        """
        configuracao = cls(
            url=settings.RABBITMQ_URL,
            exchange=settings.RABBITMQ_EXCHANGE,
            tipo_exchange=settings.RABBITMQ_EXCHANGE_TYPE,
            fila=settings.RABBITMQ_QUEUE,
            routing_key=settings.RABBITMQ_ROUTING_KEY,
            exchange_erros=settings.RABBITMQ_DEAD_LETTER_EXCHANGE,
            fila_erros=settings.RABBITMQ_DEAD_LETTER_QUEUE,
            routing_key_erros=settings.RABBITMQ_DEAD_LETTER_ROUTING_KEY,
            timeout_conexao=settings.RABBITMQ_CONNECTION_TIMEOUT,
            timeout_conexao_bloqueada=(
                settings.RABBITMQ_BLOCKED_CONNECTION_TIMEOUT
            ),
            heartbeat=settings.RABBITMQ_HEARTBEAT,
            tentativas_publicacao=settings.RABBITMQ_PUBLICATION_ATTEMPTS,
            atraso_inicial_retry=settings.RABBITMQ_RETRY_INITIAL_DELAY,
            atraso_maximo_retry=settings.RABBITMQ_RETRY_MAX_DELAY,
            certificado_ca=settings.RABBITMQ_CA_CERTIFICATE,
        )
        configuracao.validar()
        return configuracao

    def validar(self) -> None:
        """Valida os valores necessários para conexão e publicação.

        Raises:
            ConfiguracaoMensageriaError: Quando a configuração não pode
                ser usada pelo publicador.
        """
        obrigatorios = (
            self.url,
            self.exchange,
            self.tipo_exchange,
            self.fila,
            self.routing_key,
            self.exchange_erros,
            self.fila_erros,
            self.routing_key_erros,
        )
        if not all(valor.strip() for valor in obrigatorios):
            raise ConfiguracaoMensageriaError(
                "A configuração obrigatória do RabbitMQ está incompleta."
            )
        if self.tentativas_publicacao < 1:
            raise ConfiguracaoMensageriaError(
                "O RabbitMQ deve permitir ao menos uma tentativa."
            )
        tempos = (
            self.timeout_conexao,
            self.timeout_conexao_bloqueada,
            self.atraso_inicial_retry,
            self.atraso_maximo_retry,
        )
        if any(valor < 0 for valor in tempos):
            raise ConfiguracaoMensageriaError(
                "Os tempos configurados para o RabbitMQ não podem ser "
                "negativos."
            )
        if self.heartbeat < 0:
            raise ConfiguracaoMensageriaError(
                "O heartbeat do RabbitMQ não pode ser negativo."
            )
