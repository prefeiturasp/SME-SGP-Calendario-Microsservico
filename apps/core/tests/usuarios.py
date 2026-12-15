"""Usuário e permissões para os testes das views."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

from rest_framework.test import APIClient

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.authentication import UsuarioSGP
from apps.core.permissoes_novosgp import Permissao

PERFIL_TESTE = UUID("5be1e074-37d6-e911-abd6-f81654fe895d")

USUARIO_TESTE = UsuarioSGP(
    login="usuario",
    perfil=PERFIL_TESTE,
    auditoria=UsuarioAuditoria(
        nome="Pessoa de Teste", rf="000123", perfil=PERFIL_TESTE
    ),
    permissoes=frozenset(Permissao),
)


@dataclass(frozen=True)
class UsuarioSGPTeste(UsuarioSGP):
    """Usuário do token com a abrangência do perfil ativo."""

    abrangencia: AbrangenciaVigente = ABRANGENCIA_SME


def autenticar_usuario(
    cliente: APIClient,
    *,
    permissoes: Iterable[str] = USUARIO_TESTE.permissoes,
    nivel_acesso: TipoNivelAcesso = TipoNivelAcesso.SME,
    dres: Iterable[str] = (),
    ues: Iterable[tuple[str, str]] = (),
) -> None:
    """Autentica o cliente com as permissões e a abrangência informadas.

    Args:
        cliente: Cliente usado para chamar as views.
        permissoes: IDs do perfil, por padrão todos os usados na API.
        nivel_acesso: Nível de acesso do perfil, por padrão SME.
        dres: Códigos das DREs do usuário de nível DRE.
        ues: Pares (DRE, UE) do usuário de nível UE.
    """
    usuario = UsuarioSGPTeste(
        login=USUARIO_TESTE.login,
        perfil=USUARIO_TESTE.perfil,
        auditoria=USUARIO_TESTE.auditoria,
        permissoes=frozenset(permissoes),
        abrangencia=AbrangenciaVigente(
            nivel_acesso, frozenset(dres), frozenset(ues)
        ),
    )
    cliente.force_authenticate(user=cast(Any, usuario))
