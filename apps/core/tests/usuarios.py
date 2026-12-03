"""Usuário e permissões para os testes das views."""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any, cast
from uuid import UUID

from rest_framework.test import APIClient

from apps.core.auditoria import UsuarioAuditoria
from apps.core.authentication import UsuarioSGP
from apps.core.permissoes_novosgp import Permissao

USUARIO_TESTE = UsuarioSGP(
    login="usuario",
    perfil=UUID("5be1e074-37d6-e911-abd6-f81654fe895d"),
    auditoria=UsuarioAuditoria(nome="Pessoa de Teste", rf="000123"),
    permissoes=frozenset(Permissao),
)


def autenticar_usuario(
    cliente: APIClient,
    *,
    permissoes: Iterable[str] = USUARIO_TESTE.permissoes,
) -> None:
    """Autentica o cliente com as permissões informadas.

    Args:
        cliente: Cliente usado para chamar as views.
        permissoes: IDs do perfil, por padrão todos os usados na API.
    """
    usuario = replace(USUARIO_TESTE, permissoes=frozenset(permissoes))
    cliente.force_authenticate(user=cast(Any, usuario))
