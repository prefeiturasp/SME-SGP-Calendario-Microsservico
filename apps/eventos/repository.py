"""Acesso ao banco do app eventos.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from apps.core.repository import RepositorioBase
from apps.eventos.models import Evento, EventoFechamento, EventoTipo

class RepositorioTipoEvento(RepositorioBase[EventoTipo]):
    """Persiste tipos de evento com as operações compartilhadas."""

    def __init__(self) -> None:
        """Configura o model de tipo de evento."""
        super().__init__(EventoTipo)
