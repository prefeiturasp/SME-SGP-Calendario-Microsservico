"""Testes do cliente do MS Institucional."""

import json
from typing import Any
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase, override_settings
from sme_sidecar_sdk import Settings
from sme_sidecar_sdk.http import HTTPClient

from apps.core.cliente_http import ClienteServico, fechar_clientes
from apps.core.excecoes import ErroDominio
from apps.institucional.client import (
    ClienteInstitucional,
    obter_cliente_institucional,
)
from apps.institucional.constants import CODIGO_INSTITUCIONAL_INDISPONIVEL

URL_BASE = "https://institucional.teste/api/v1/institucional"
CHAVE = "chave-institucional-teste"
APIS_EXTERNAS = {"institucional": {"URL": URL_BASE, "API_KEY": CHAVE}}


class GravadorDeRequisicoes:
    """Registra requisições e devolve uma resposta configurada."""

    def __init__(
        self, resposta: object = None, status_code: int = 200
    ) -> None:
        """Inicializa o gravador com a resposta esperada."""
        self.requisicoes: list[httpx.Request] = []
        self.resposta = resposta
        self.status_code = status_code

    def __call__(self, requisicao: httpx.Request) -> httpx.Response:
        """Registra uma requisição e devolve a resposta configurada."""
        self.requisicoes.append(requisicao)
        if self.status_code == 204:
            return httpx.Response(self.status_code)
        return httpx.Response(self.status_code, json=self.resposta)

    def montar_http(self, **opcoes: Any) -> HTTPClient:
        """Monta o cliente HTTP do SDK sem acesso à rede."""
        return HTTPClient(
            "ms-institucional-teste",
            settings=Settings(
                retry_enabled=False, circuit_breaker_enabled=False
            ),
            transport=httpx.MockTransport(self),
            **opcoes,
        )


class ClienteInstitucionalTest(SimpleTestCase):
    """Valida as chamadas aos endpoints institucionais."""

    def test_busca_dres_por_lista_de_codigos(self) -> None:
        """Envia os códigos no corpo do POST e devolve a resposta."""
        esperado = [
            {
                "codigoDRE": "108100",
                "nomeDRE": "DRE BUTANTÃ",
                "siglaDRE": "DRE - BT",
            }
        ]
        gravador = GravadorDeRequisicoes(esperado)
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            resultado = ClienteInstitucional(
                ClienteServico(URL_BASE, "institucional")
            ).buscar_dres(["108100", "108200"])

        requisicao = gravador.requisicoes[0]
        self.assertEqual(resultado, esperado)
        self.assertEqual(requisicao.method, "POST")
        self.assertEqual(requisicao.url.path, "/api/v1/institucional/dres/")
        self.assertEqual(json.loads(requisicao.content), ["108100", "108200"])

    def test_busca_ues_com_codigos_repetidos(self) -> None:
        """Envia cada código como parâmetro e inclui unidades parceiras."""
        esperado = [{"codigoEscola": "019251", "nomeEscola": "UE A"}]
        gravador = GravadorDeRequisicoes(esperado)
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            resultado = ClienteInstitucional(
                ClienteServico(URL_BASE, "institucional")
            ).buscar_ues(["019251", "019252"])

        requisicao = gravador.requisicoes[0]
        self.assertEqual(resultado, esperado)
        self.assertEqual(requisicao.method, "GET")
        self.assertEqual(
            requisicao.url.path,
            "/api/v1/institucional/escolas/unidades/",
        )
        self.assertEqual(
            requisicao.url.params.get_list("codigos"), ["019251", "019252"]
        )
        self.assertEqual(requisicao.url.params["apenasParceiras"], "false")

    def test_dres_sem_conteudo_retorna_none(self) -> None:
        """Representa o status 204 sem interpretar corpo JSON."""
        gravador = GravadorDeRequisicoes(status_code=204)
        http = gravador.montar_http(base_url=URL_BASE)
        self.addCleanup(http.close)

        with patch(
            "apps.core.cliente_http.build_http_client", return_value=http
        ):
            resultado = ClienteInstitucional(
                ClienteServico(URL_BASE, "institucional")
            ).buscar_dres(["108100"])

        self.assertIsNone(resultado)


@override_settings(APIS_EXTERNAS=APIS_EXTERNAS)
class ObterClienteInstitucionalTest(SimpleTestCase):
    """Valida a criação do cliente pela configuração do ambiente."""

    def setUp(self) -> None:
        """Remove clientes compartilhados antes de cada teste."""
        fechar_clientes()
        self.addCleanup(fechar_clientes)

    def test_usa_url_e_chave_da_configuracao(self) -> None:
        """Monta o cliente e envia a chave no header esperado."""
        gravador = GravadorDeRequisicoes([])

        def montar_sem_rede(_nome: str, **opcoes: Any) -> HTTPClient:
            return gravador.montar_http(**opcoes)

        with patch(
            "apps.core.cliente_http.build_http_client",
            side_effect=montar_sem_rede,
        ):
            obter_cliente_institucional().buscar_ues(["019251"])

        requisicao = gravador.requisicoes[0]
        self.assertEqual(requisicao.headers["X-API-Key"], CHAVE)

    def test_recusa_configuracao_incompleta(self) -> None:
        """Informa indisponibilidade sem registrar a chave no log."""
        for configuracao in (
            {"URL": "", "API_KEY": CHAVE},
            {"URL": URL_BASE, "API_KEY": ""},
        ):
            with (
                self.subTest(configuracao=configuracao),
                override_settings(
                    APIS_EXTERNAS={"institucional": configuracao}
                ),
                self.assertLogs(
                    "apps.institucional.client", level="WARNING"
                ) as logs,
                self.assertRaises(ErroDominio) as erro,
            ):
                obter_cliente_institucional()
            self.assertEqual(
                erro.exception.codigo, CODIGO_INSTITUCIONAL_INDISPONIVEL
            )
            self.assertNotIn(CHAVE, logs.output[0])
