"""Exceções da infraestrutura de mensageria."""


class MensageriaError(Exception):
    """Indica que a publicação no broker não foi concluída."""


class ConfiguracaoMensageriaError(MensageriaError):
    """Indica ausência ou inconsistência na configuração do RabbitMQ."""
