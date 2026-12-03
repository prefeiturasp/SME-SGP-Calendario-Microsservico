"""Testes da autoria em requisições sem usuário autenticado."""

from django.test import SimpleTestCase
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.excecoes import ErroDominio
from apps.core.usuario_requisicao import (
    CODIGO_USUARIO_NAO_INFORMADO,
    exigir_usuario,
    obter_usuario,
)


class ExigirUsuarioTest(SimpleTestCase):
    """Confere a exigência de usuário nas escritas."""

    def test_cabecalhos_nao_definem_autoria_sem_autenticacao(self) -> None:
        """Recusa nome e RF informados apenas nos cabeçalhos."""
        request = Request(
            APIRequestFactory().get(
                "/",
                HTTP_X_USUARIO_NOME="Pessoa de Teste",
                HTTP_X_USUARIO_RF="000123",
            )
        )
        self.assertIsNone(obter_usuario(request))
        with self.assertRaises(ErroDominio) as erro:
            exigir_usuario(request)
        self.assertEqual(erro.exception.codigo, CODIGO_USUARIO_NAO_INFORMADO)
