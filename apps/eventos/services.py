"""Regras de negócio do app eventos.

Orquestra os repositórios. Não importa do DRF nem do HTTP do Django.
"""

from collections.abc import Mapping, Sequence

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.repository import RespostaPaginada
from apps.eventos.repository import RepositorioTipoEvento

class ServicoTipoEvento:
    """Define os casos de tipos de evento."""

    pass

