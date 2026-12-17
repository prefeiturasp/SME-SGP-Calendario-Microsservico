"""Testes das views HTTP do app abrangencia."""

from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from apps.core.tests.usuarios import PERFIL_TESTE, autenticar_usuario

URL = "/api/v1/abrangencia/anos-letivos"
URL_DRES = "/api/v1/abrangencia/dres"
URL_UES = "/api/v1/abrangencia/dres/108100/ues"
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


class TestDresAbrangenciaView(SimpleTestCase):
    """Confere o endpoint de DREs por abrangência."""

    def setUp(self) -> None:
        """Prepara um cliente autenticado."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    @patch(SERVICO)
    def test_lista_dres_do_perfil_com_filtros(
        self, servico: MagicMock
    ) -> None:
        """Repassa perfil e filtros e devolve as DREs do service."""
        dres = [
            {
                "abreviacao": "DRE JT",
                "codigo": "108100",
                "nome": "DRE JAÇANÃ TREMEMBÉ",
                "id": 1,
            }
        ]
        instancia = servico.return_value
        instancia.listar_dres.return_value = dres

        resposta = self.cliente.get(
            URL_DRES,
            {
                "considera_historico": "true",
                "modalidade": "3",
                "periodo": "2",
                "ano_letivo": "2026",
                "filtro": "tremembé",
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), dres)
        instancia.listar_dres.assert_called_once_with(
            "usuario",
            PERFIL_TESTE,
            True,
            3,
            2,
            2026,
            "tremembé",
        )

    @patch(SERVICO)
    def test_usa_filtros_padrao(self, servico: MagicMock) -> None:
        """Sem query, desconsidera histórico e filtros opcionais."""
        instancia = servico.return_value
        instancia.listar_dres.return_value = []

        resposta = self.cliente.get(URL_DRES)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), [])
        instancia.listar_dres.assert_called_once_with(
            "usuario", PERFIL_TESTE, False, None, None, None, None
        )

    @patch(SERVICO)
    def test_recusa_filtros_invalidos(self, servico: MagicMock) -> None:
        """Não consulta a abrangência quando a query é inválida."""
        resposta = self.cliente.get(URL_DRES, {"modalidade": "inválida"})

        self.assertEqual(resposta.status_code, 400)
        servico.return_value.listar_dres.assert_not_called()

    def test_exige_autenticacao(self) -> None:
        """Recusa a consulta sem um token Bearer válido."""
        resposta = APIClient().get(URL_DRES)

        self.assertEqual(resposta.status_code, 401)


class TestUesAbrangenciaView(SimpleTestCase):
    """Confere o endpoint de UEs por DRE e abrangência."""

    def setUp(self) -> None:
        """Prepara um cliente autenticado."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    @patch(SERVICO)
    def test_lista_ues_da_dre_com_filtros(self, servico: MagicMock) -> None:
        """Repassa DRE, perfil e filtros e devolve as UEs do service."""
        ues = [
            {
                "codigo": "094765",
                "nomeSimples": "UE TESTE",
                "tipoEscola": 1,
                "id": 10,
                "nome": "EMEF UE TESTE",
                "ehInfantil": False,
            }
        ]
        instancia = servico.return_value
        instancia.listar_ues.return_value = ues

        parametros: dict[str, str | list[str]] = {
            "considera_historico": "true",
            "modalidade": "3",
            "periodo": "2",
            "ano_letivo": "2026",
            "filtro": "teste",
            "anos_turma": ["1", "3"],
            "considera_novas_ues": "true",
            "filtrar_tipo_escola_por_ano_letivo": "true",
        }
        resposta = self.cliente.get(URL_UES, parametros)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), ues)
        instancia.listar_ues.assert_called_once_with(
            "usuario",
            PERFIL_TESTE,
            "108100",
            True,
            3,
            2,
            2026,
            "teste",
            [1, 3],
            True,
            True,
        )

    @patch(SERVICO)
    def test_usa_filtros_padrao(self, servico: MagicMock) -> None:
        """Sem query, usa os padrões e não restringe as UEs."""
        instancia = servico.return_value
        instancia.listar_ues.return_value = []

        resposta = self.cliente.get(URL_UES)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), [])
        instancia.listar_ues.assert_called_once_with(
            "usuario",
            PERFIL_TESTE,
            "108100",
            False,
            None,
            None,
            None,
            None,
            None,
            False,
            False,
        )

    @patch(SERVICO)
    def test_recusa_filtros_invalidos(self, servico: MagicMock) -> None:
        """Não consulta a abrangência quando a query é inválida."""
        resposta = self.cliente.get(URL_UES, {"anos_turma": "inválido"})

        self.assertEqual(resposta.status_code, 400)
        servico.return_value.listar_ues.assert_not_called()

    def test_exige_autenticacao(self) -> None:
        """Recusa a consulta sem um token Bearer válido."""
        resposta = APIClient().get(URL_UES)

        self.assertEqual(resposta.status_code, 401)
