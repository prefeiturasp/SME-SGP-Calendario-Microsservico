"""Testes dos valores compartilhados de auditoria."""

from dataclasses import FrozenInstanceError
from uuid import UUID

from django.test import SimpleTestCase

from apps.core.auditoria import SISTEMA, UsuarioAuditoria


class TestUsuarioAuditoria(SimpleTestCase):
    """Valida a identificação usada nas colunas de auditoria."""

    def test_sistema_tem_identificacao_padrao(self) -> None:
        """Mantém nome e RF convencionados para operações do sistema."""
        self.assertEqual(SISTEMA, UsuarioAuditoria(nome="Sistema", rf="0"))

    def test_usuario_e_imutavel(self) -> None:
        """Impede alteração da autoria depois de sua criação."""
        usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        atributo = "nome"

        with self.assertRaises(FrozenInstanceError):
            setattr(usuario, atributo, "Outro nome")

    def test_perfil_e_transitorio_e_opcional(self) -> None:
        """Mantém o perfil ativo sem alterar o contrato mínimo de auditoria."""
        perfil = UUID("5be1e074-37d6-e911-abd6-f81654fe895d")

        usuario = UsuarioAuditoria(nome="Maria", rf="1234567", perfil=perfil)

        self.assertEqual(usuario.perfil, perfil)
        self.assertIsNone(SISTEMA.perfil)
