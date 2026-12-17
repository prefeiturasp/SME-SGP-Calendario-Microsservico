"""Testes das views HTTP do app abrangencia."""

from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from apps.core.tests.usuarios import PERFIL_TESTE, autenticar_usuario

URL = "/api/v1/abrangencia/anos-letivos"
SERVICO = "apps.abrangencia.api.views.ServicoAbrangencia"


class TestAnosLetivosAbrangenciaView(SimpleTestCase):
    """Confere o endpoint de anos letivos por abrangência."""

    def setUp(self) -> None:
        """Prepara um cliente autenticado."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    @patch(SERVICO)
    def test_lista_anos_do_perfil_com_filtros(
        self, servico: MagicMock
    ) -> None:
        """Repassa usuário, perfil e filtros e devolve a lista do service."""
        instancia = servico.return_value
        instancia.listar_anos_letivos.return_value = [2026, 2025]

        resposta = self.cliente.get(
            URL,
            {"considera_historico": "true", "ano_minimo": "2025"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), [2026, 2025])
        instancia.listar_anos_letivos.assert_called_once_with(
            "usuario", PERFIL_TESTE, True, 2025
        )

    @patch(SERVICO)
    def test_usa_filtros_padrao(self, servico: MagicMock) -> None:
        """Sem query, desconsidera histórico e não limita o ano."""
        instancia = servico.return_value
        instancia.listar_anos_letivos.return_value = []

        resposta = self.cliente.get(URL)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), [])
        instancia.listar_anos_letivos.assert_called_once_with(
            "usuario", PERFIL_TESTE, False, None
        )

    @patch(SERVICO)
    def test_recusa_filtros_invalidos(self, servico: MagicMock) -> None:
        """Não consulta a abrangência quando a query é inválida."""
        resposta = self.cliente.get(URL, {"ano_minimo": "0"})

        self.assertEqual(resposta.status_code, 400)
        servico.return_value.listar_anos_letivos.assert_not_called()

    def test_exige_autenticacao(self) -> None:
        """Recusa a consulta sem um token Bearer válido."""
        cliente = APIClient()

        resposta = cliente.get(URL)

        self.assertEqual(resposta.status_code, 401)
