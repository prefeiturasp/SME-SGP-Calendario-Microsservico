"""Testes das views HTTP do app abrangencia."""

from unittest.mock import MagicMock, patch
from uuid import UUID

from django.test import SimpleTestCase
from rest_framework.test import APIClient

from apps.core.constants import ModalidadePedagogica
from apps.core.tests.usuarios import (
    PERFIL_TESTE,
    USUARIO_TESTE,
    autenticar_usuario,
)

URL = "/api/v1/abrangencia/anos-letivos"
URL_DRES = "/api/v1/abrangencia/dres"
URL_UES = "/api/v1/abrangencia/dres/108100/ues"
URL_CALENDARIOS = "/api/v1/abrangencia/calendarios"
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


class TestCalendariosAbrangenciaView(SimpleTestCase):
    """Confere o endpoint de calendários por abrangência."""

    def setUp(self) -> None:
        """Prepara um cliente autenticado."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    @patch(SERVICO)
    def test_lista_calendarios_com_filtro_por_nome(
        self, servico: MagicMock
    ) -> None:
        """Repassa os filtros e devolve uma página no contrato público."""
        modalidade = UUID("3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d")
        codigo = UUID("e7412d9c-e17d-481a-9726-c1a531f42a3f")
        servico.return_value.listar_tipos_calendario.return_value = {
            "itens": [
                {
                    "codigo_uuid": codigo,
                    "nome": "Calendário anual",
                    "ano_letivo": 2026,
                    "periodo": 1,
                    "modalidade_codigo_uuid": modalidade,
                    "semestre": None,
                    "migrado": False,
                    "situacao": True,
                }
            ],
            "tamanho_pagina": 20,
            "total_itens": 1,
            "pagina_atual": 1,
        }

        resposta = self.cliente.get(
            URL_CALENDARIOS,
            {
                "ano_letivo": "2026",
                "pagina_atual": "2",
                "tamanho_pagina": "20",
                "modalidade": "5",
                "periodo": "1",
                "nome": "anual",
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["pagina_atual"], 2)
        self.assertEqual(
            resposta.json()["itens"][0]["nome"],
            "2026 - Calendário anual",
        )
        servico.return_value.listar_tipos_calendario.assert_called_once_with(
            USUARIO_TESTE.auditoria,
            2026,
            1,
            20,
            ModalidadePedagogica.ENSINO_FUNDAMENTAL,
            1,
            "anual",
        )

    @patch(SERVICO)
    def test_aceita_consulta_sem_ano_letivo(self, servico: MagicMock) -> None:
        """Delega a consulta de todos os anos quando o filtro está ausente."""
        servico.return_value.listar_tipos_calendario.return_value = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        resposta = self.cliente.get(URL_CALENDARIOS, {"nome": "anual"})

        self.assertEqual(resposta.status_code, 200)
        servico.return_value.listar_tipos_calendario.assert_called_once_with(
            USUARIO_TESTE.auditoria,
            None,
            0,
            10,
            None,
            None,
            "anual",
        )

    def test_exige_autenticacao(self) -> None:
        """Recusa a consulta sem um token Bearer válido."""
        resposta = APIClient().get(URL_CALENDARIOS, {"ano_letivo": 2026})

        self.assertEqual(resposta.status_code, 401)
