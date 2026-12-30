"""Usuário gravado nas colunas de auditoria."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class UsuarioAuditoria:
    """Identificação e perfil transitório de quem executa uma operação.

    Attributes:
        nome: Nome do usuário informado no token da requisição.
        rf: RF do usuário informado no token da requisição.
        perfil: Perfil selecionado do usuário informado no token da
            requisição.
    """

    nome: str
    rf: str
    perfil: UUID | None = None


SISTEMA = UsuarioAuditoria(nome="Sistema", rf="0")
