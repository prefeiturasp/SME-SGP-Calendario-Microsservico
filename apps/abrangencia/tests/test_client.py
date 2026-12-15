"""Testes do cliente do MS-Abrangência."""

from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID

import httpx
from django.test import SimpleTestCase, override_settings
from sme_sidecar_sdk import CircuitOpenError, Settings, correlation_context
from sme_sidecar_sdk.http import HTTPClient

from apps.abrangencia.client import (
    ClienteAbrangencia,
    obter_cliente_abrangencia,
)
from apps.abrangencia.constants import CODIGO_ABRANGENCIA_INDISPONIVEL
from apps.core.cliente_http import ClienteServico, fechar_clientes
from apps.core.excecoes import ErroDominio

URL_BASE = "https://abrangencia.teste/api/abrangencia"
CHAVE = "chave-de-teste"
APIS_EXTERNAS = {"abrangencia": {"URL": URL_BASE, "API_KEY": CHAVE}}
PERFIL = UUID("40e1e074-37d6-e911-abd6-f81654fe895d")
RESPOSTA = {"tipo": 2, "tipo_perfil": "DRE", "dres": ["108100"], "ues": []}


class GravadorDeRequisicoes:
    """Registra as requisições e devolve a resposta padrão."""

    def __init__(
        self, resposta: object = RESPOSTA, status_code: int = 200
    ) -> None:
        """Inicializa a lista de requisições."""
        self.requisicoes: list[httpx.Request] = []
        self.resposta = resposta
        self.status_code = status_code

    def __call__(self, requisicao: httpx.Request) -> httpx.Response:
        """Registra a requisição e devolve a resposta padrão."""
        self.requisicoes.append(requisicao)
        if self.status_code == 204:
            return httpx.Response(self.status_code)
        return httpx.Response(self.status_code, json=self.resposta)

    def montar_http(self, **opcoes: Any) -> HTTPClient:
        """Monta o cliente HTTP do SDK sem rede, retry nem circuito.

        Args:
            **opcoes: Argumentos do cliente, como base_url e headers.
        """
        return HTTPClient(
            "ms-abrangencia-teste",
            settings=Settings(
                retry_enabled=False, circuit_breaker_enabled=False
            ),
            transport=httpx.MockTransport(self),
            **opcoes,
        )


class ClienteAbrangenciaTest(SimpleTestCase):
    """Consulta do nível de acesso vigente no MS."""

    def test_consulta_o_nivel_vigente(self) -> None:
        """Chama a rota com o login e o X-Request-ID."""
        gravador = GravadorDeRequisicoes()
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with (
            patch(
                "apps.core.cliente_http.build_http_client", return_value=http
            ),
            correlation_context(correlation_id="abc-123"),
        ):
            corpo = ClienteAbrangencia(
                ClienteServico(URL_BASE, "abrangencia")
            ).buscar_nivel_acesso_vigente("joao/silva ?#", PERFIL)

        requisicao = gravador.requisicoes[0]
        self.assertEqual(corpo, RESPOSTA)
        self.assertEqual(requisicao.method, "GET")
        self.assertEqual(
            requisicao.url.raw_path.decode(),
            "/api/abrangencia/usuarios/joao%2Fsilva%20%3F%23/perfil/"
            f"{PERFIL}/nivel-acesso-vigente",
        )
        self.assertEqual(requisicao.headers["X-Request-ID"], "abc-123")

    def test_consulta_anos_letivos_com_filtros(self) -> None:
        """Monta a rota histórica e envia o menor ano."""
        gravador = GravadorDeRequisicoes([2026, 2025])
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            resultado = ClienteAbrangencia(
                ClienteServico(URL_BASE, "abrangencia")
            ).buscar_anos_letivos("1234567", PERFIL, True, 2025)

        requisicao = gravador.requisicoes[0]
        self.assertEqual(resultado, [2026, 2025])
        self.assertEqual(
            requisicao.url.path,
            "/api/abrangencia/usuarios/login/1234567/perfil/"
            f"{PERFIL}/true/anos-letivos",
        )
        self.assertEqual(requisicao.url.params["anoMinimo"], "2025")

    def test_consulta_dres_omite_filtros_ausentes(self) -> None:
        """Envia apenas os filtros de DRE informados."""
        gravador = GravadorDeRequisicoes([])
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            ClienteAbrangencia(
                ClienteServico(URL_BASE, "abrangencia")
            ).buscar_dres("1234567", PERFIL, modalidade=3, filtro="teste")

        parametros = gravador.requisicoes[0].url.params
        self.assertEqual(
            dict(parametros), {"modalidade": "3", "filtro": "teste"}
        )

    def test_consulta_ues_repete_anos_de_turma(self) -> None:
        """Preserva todos os anos de turma na query string."""
        gravador = GravadorDeRequisicoes([])
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            ClienteAbrangencia(
                ClienteServico(URL_BASE, "abrangencia")
            ).buscar_ues(
                "1234567",
                PERFIL,
                "108100",
                anos_turma=[1, 3],
                considera_novas_ues=True,
            )

        requisicao = gravador.requisicoes[0]
        self.assertEqual(
            requisicao.url.params.get_list("anosTurma"), ["1", "3"]
        )
        self.assertEqual(requisicao.url.params["consideraNovasUEs"], "true")
        self.assertIn("/dres/108100/ues", requisicao.url.path)

    def test_resposta_sem_conteudo_vira_none(self) -> None:
        """Representa o status 204 sem tentar interpretar JSON."""
        gravador = GravadorDeRequisicoes(status_code=204)
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            resultado = ClienteAbrangencia(
                ClienteServico(URL_BASE, "abrangencia")
            ).buscar_dres("1234567", PERFIL)

        self.assertIsNone(resultado)


@override_settings(APIS_EXTERNAS=APIS_EXTERNAS)
class ObterClienteAbrangenciaTest(SimpleTestCase):
    """Cliente único do processo, montado pela configuração."""

    def setUp(self) -> None:
        """Começa cada teste sem cliente guardado."""
        fechar_clientes()
        self.addCleanup(fechar_clientes)

    def test_monta_uma_vez_com_url_e_chave_da_configuracao(self) -> None:
        """Reaproveita o cliente e chama o MS com a chave no header."""
        gravador = GravadorDeRequisicoes()

        def montar_sem_rede(_nome: str, **opcoes: Any) -> HTTPClient:
            http = gravador.montar_http(**opcoes)
            return http

        with patch(
            "apps.core.cliente_http.build_http_client",
            side_effect=montar_sem_rede,
        ) as construir:
            cliente = obter_cliente_abrangencia()
            cliente.buscar_nivel_acesso_vigente("1234567", PERFIL)
            obter_cliente_abrangencia().buscar_nivel_acesso_vigente(
                "1234567", PERFIL
            )

        construir.assert_called_once_with("abrangencia", base_url=URL_BASE)
        self.assertEqual(gravador.requisicoes[0].headers["X-API-Key"], CHAVE)

    def test_recusa_configuracao_vazia(self) -> None:
        """Levanta indisponibilidade e avisa no log sem URL ou sem chave."""
        for configuracao in (
            {"URL": "", "API_KEY": CHAVE},
            {"URL": URL_BASE, "API_KEY": ""},
        ):
            with (
                self.subTest(configuracao=configuracao),
                override_settings(APIS_EXTERNAS={"abrangencia": configuracao}),
                self.assertLogs(
                    "apps.abrangencia.client", level="WARNING"
                ) as logs,
                self.assertRaises(ErroDominio) as erro,
            ):
                obter_cliente_abrangencia()
            self.assertEqual(
                erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
            )
            self.assertNotIn(CHAVE, logs.output[0])

    def test_circuito_aberto_vira_erro_de_conexao(self) -> None:
        """Converte a falha do SDK em erro de transporte HTTP."""
        http = MagicMock()
        http.get.side_effect = CircuitOpenError("circuito aberto")
        with (
            patch(
                "apps.core.cliente_http.build_http_client", return_value=http
            ),
            self.assertRaises(httpx.ConnectError),
        ):
            obter_cliente_abrangencia().buscar_nivel_acesso_vigente(
                "1234567", PERFIL
            )
