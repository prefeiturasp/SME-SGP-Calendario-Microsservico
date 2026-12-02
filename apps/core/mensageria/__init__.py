"""Infraestrutura compartilhada de mensageria RabbitMQ."""

from apps.core.mensageria.contratos import PublicadorMensagem
from apps.core.mensageria.publicador_rabbitmq import PublicadorRabbitMQ

__all__ = ["PublicadorMensagem", "PublicadorRabbitMQ"]
