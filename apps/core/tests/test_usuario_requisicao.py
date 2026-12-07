"""Testes da autoria em requisições sem usuário autenticado."""

from django.test import SimpleTestCase
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.auditoria import UsuarioAuditoria
from apps.core.excecoes import ErroDominio
from apps.core.usuario_requisicao import (
    CODIGO_USUARIO_NAO_INFORMADO,
    exigir_usuario,
    obter_usuario,
)


def _requisicao(**headers: str) -> Request:
    """Monta uma requisição com os headers informados.

    Args:
        **headers: Headers no formato WSGI, como o do RF do usuário.

    Returns:
        Requisição do DRF.
    """
    requisicao = APIRequestFactory().get("/")
    requisicao.META.update(headers)
    return Request(requisicao)


class ObterUsuarioTest(SimpleTestCase):
    """Confere a leitura dos headers do usuário."""

    def test_sem_rf_nao_ha_usuario(self) -> None:
        """Sem o header do RF não há usuário."""
        self.assertIsNone(obter_usuario(_requisicao()))

    def test_rf_em_branco_nao_ha_usuario(self) -> None:
        """RF só com espaços é tratado como ausente."""
        self.assertIsNone(obter_usuario(_requisicao(HTTP_X_USUARIO_RF=" ")))

    def test_le_nome_e_rf(self) -> None:
        """Lê o nome e o RF, sem espaços nas pontas."""
        usuario = obter_usuario(
            _requisicao(
                HTTP_X_USUARIO_RF=" 0000001 ",
                HTTP_X_USUARIO_NOME=" Fulano de Tal ",
            )
        )

        self.assertEqual(
            usuario, UsuarioAuditoria(nome="Fulano de Tal", rf="0000001")
        )

    def test_so_com_rf_deixa_o_nome_vazio(self) -> None:
        """Sem o header do nome, o nome fica vazio."""
        usuario = obter_usuario(_requisicao(HTTP_X_USUARIO_RF="0000001"))

        self.assertEqual(usuario, UsuarioAuditoria(nome="", rf="0000001"))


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
