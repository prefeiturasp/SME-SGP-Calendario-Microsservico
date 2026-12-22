"""Integração do Bearer e do middleware nas rotas reais de consulta."""

from secrets import token_hex
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.calendario.api import bimestres
from apps.calendario.api import views as calendario
from apps.core.permissoes import obter_permissoes_exigidas
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.eventos.api import views as eventos

CHAVE_API_TESTE = token_hex(16)


class MatrizPermissoesTest(SimpleTestCase):
    """Confere os IDs de permissão por operação."""

    def test_operacoes_seguem_a_matriz(self) -> None:
        """Compara as permissões declaradas com os IDs."""
        operacoes = (
            (calendario.TiposCalendarioView.get, {"64", "68", "88"}),
            (calendario.TiposCalendarioView.post, {"65"}),
            (calendario.TipoCalendarioDetalheView.get, {"64", "88"}),
            (calendario.TipoCalendarioDetalheView.put, {"67"}),
            (calendario.TiposCalendarioExcluirView.delete, {"66"}),
            (calendario.FeriadoCalendarioListaView.get, {"80", "88", "91"}),
            (calendario.FeriadoCalendarioListaView.post, {"81", "83"}),
            (calendario.FeriadoCalendarioDetalheView.get, {"80"}),
            (calendario.FeriadoCalendarioDetalheView.put, {"81", "83"}),
            (calendario.FeriadoCalendarioDetalheView.delete, {"82"}),
            (calendario.FeriadoCalendarioExcluirView.delete, {"82"}),
            (bimestres.BimestresView.get, {"68"}),
            (bimestres.BimestresView.post, {"69"}),
            (bimestres.BimestresView.put, {"71"}),
            (eventos.EventoListaView.get, {"88"}),
            (eventos.EventoListaView.post, {"89"}),
            (eventos.EventoListaView.delete, {"90"}),
            (eventos.EventoDetalheView.get, {"88"}),
            (eventos.EventoDetalheView.put, {"91"}),
            (eventos.TiposDeEventoView.get, {"84", "88"}),
            (eventos.TiposDeEventoView.post, {"85"}),
            (eventos.TipoEventoDetalheView.get, {"84", "88"}),
            (eventos.TipoEventoDetalheView.put, {"87"}),
            (eventos.TiposDeEventoExcluirView.delete, {"86"}),
            (eventos.TiposDoMesView.get, {"88"}),
            (eventos.EventosDoDiaView.get, {"88"}),
            (calendario.DiasLetivosView.get, {"10", "60"}),
        )
        for operacao, permissoes in operacoes:
            with self.subTest(operacao=operacao.__qualname__):
                self.assertEqual(
                    obter_permissoes_exigidas(operacao), permissoes
                )


@override_settings(
    API_KEY=CHAVE_API_TESTE,
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
    CORS_ALLOWED_ORIGINS=["https://front.example"],
)
class TestPermissoesRotas(SimpleTestCase):
    """Testa as rotas protegidas com JWTs assinados para a suíte."""

    def test_rotas_aceitam_bearer_do_perfil(self) -> None:
        """Permite GET e HEAD com uma das permissões previstas."""
        cliente = APIClient()
        token = gerar_token(roles=["88"])
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        rotas = (
            (
                "tipo-calendario-lista",
                "apps.calendario.api.views.ServicoTipoCalendario",
            ),
            (
                "tipo-feriado-lista",
                "apps.calendario.api.views.ServicoFeriadoCalendario",
            ),
        )
        for nome, caminho in rotas:
            with self.subTest(nome=nome), patch(caminho) as servico:
                servico.return_value.listar.return_value = {
                    "itens": [],
                    "tamanho_pagina": 10,
                    "total_itens": 0,
                    "pagina_atual": 0,
                }
                url = reverse(nome)
                self.assertEqual(cliente.get(url).status_code, 200)
                self.assertEqual(cliente.head(url).status_code, 200)

    def test_periodos_escolares_podem_listar_calendarios(self) -> None:
        """Permite selecionar calendários apenas com a permissão 68."""
        cliente = APIClient()
        token = gerar_token(roles=["68"])
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        with patch(
            "apps.calendario.api.views.ServicoTipoCalendario"
        ) as servico:
            servico.return_value.listar.return_value = {
                "itens": [],
                "tamanho_pagina": 10,
                "total_itens": 0,
                "pagina_atual": 0,
            }
            self.assertEqual(
                cliente.get(reverse("tipo-calendario-lista")).status_code,
                200,
            )

    def test_tipo_calendario_exige_bearer_e_permissao(self) -> None:
        """Exige permissão em GET e HEAD e permite OPTIONS autenticado."""
        cliente = APIClient()
        token = gerar_token(omitir=("roles",))
        url = reverse("tipo-calendario-lista")
        resposta = cliente.get(url, HTTP_X_API_KEY=CHAVE_API_TESTE)
        self.assertEqual(resposta.status_code, 401)
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(cliente.get(url).status_code, 403)
        self.assertEqual(cliente.head(url).status_code, 403)
        self.assertEqual(cliente.options(url).status_code, 200)

    def test_modalidades_exige_bearer_sem_exigir_permissao(self) -> None:
        """Aceita JWT sem permissões e recusa chamadas sem Bearer."""
        url = reverse("modalidade-lista")
        cliente = APIClient()
        with patch("apps.calendario.api.views.ServicoModalidade") as servico:
            self.assertEqual(cliente.get(url).status_code, 401)
            invalido = cliente.get(url, HTTP_AUTHORIZATION="Bearer invalido")
            self.assertEqual(invalido.status_code, 401)
            apenas_chave = cliente.get(url, HTTP_X_API_KEY=CHAVE_API_TESTE)
            self.assertEqual(apenas_chave.status_code, 401)
            servico.assert_not_called()
            servico.return_value.listar.return_value = {
                "itens": [],
                "tamanho_pagina": 10,
                "total_itens": 0,
                "pagina_atual": 0,
            }
            for token in (
                gerar_token(roles=[]),
                gerar_token(omitir=("roles",)),
            ):
                resposta = cliente.get(
                    url, HTTP_AUTHORIZATION=f"Bearer {token}"
                )
                self.assertEqual(resposta.status_code, 200)

    def test_permite_header_authorization(self) -> None:
        """Responde ao navegador antes da autenticação DRF."""
        resposta = APIClient().options(
            reverse("tipo-calendario-lista"),
            HTTP_ORIGIN="https://front.example",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization",
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta["Access-Control-Allow-Origin"], "https://front.example"
        )
        self.assertIn(
            "authorization", resposta["Access-Control-Allow-Headers"]
        )

    def test_eventos_exigem_permissao_por_metodo(self) -> None:
        """Bloqueia operações sem Bearer ou sem a permissão exigida."""
        codigo = "00000000-0000-0000-0000-000000000005"
        operacoes = (
            ("eventos-lista", (), ("get", "post", "delete")),
            ("eventos-detalhe", (codigo,), ("get", "put")),
            ("tipos-de-evento", (), ("get", "post")),
            ("tipos-de-evento-detalhe", (codigo,), ("get", "put")),
            ("tipos-de-evento-excluir", (), ("delete",)),
        )
        cliente = APIClient()
        token = gerar_token(roles=["80"])
        for rota, argumentos, metodos in operacoes:
            url = reverse(rota, args=argumentos)
            for metodo in metodos:
                with self.subTest(rota=rota, metodo=metodo):
                    chamar = getattr(cliente, metodo)
                    self.assertEqual(chamar(url).status_code, 401)
                    resposta = chamar(
                        url, HTTP_AUTHORIZATION=f"Bearer {token}"
                    )
                    self.assertEqual(resposta.status_code, 403)
