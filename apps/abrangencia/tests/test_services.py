"""Testes do serviço que traduz o nível de acesso vigente do MS."""

import json
from unittest.mock import MagicMock
from uuid import UUID

import httpx
from django.test import SimpleTestCase, override_settings

from apps.abrangencia.client import ClienteAbrangencia
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.excecoes import ErroDominio

LOGIN = "1234567"
PERFIL = UUID("40e1e074-37d6-e911-abd6-f81654fe895d")
PEDIDO = httpx.Request("GET", "https://abrangencia.teste/usuarios")
SEM_CORPO = object()


def erro_http(status: int, corpo: object = SEM_CORPO) -> httpx.HTTPStatusError:
    """Monta o erro que o SDK retorna numa resposta 4xx ou 5xx.

    Args:
        status: Status HTTP da resposta.
        corpo: Corpo JSON da resposta; sem ele, a resposta vem vazia.
    """
    if corpo is SEM_CORPO:
        resposta = httpx.Response(status, request=PEDIDO)
    else:
        resposta = httpx.Response(status, json=corpo, request=PEDIDO)
    return httpx.HTTPStatusError("erro", request=PEDIDO, response=resposta)


class ServicoAbrangenciaTest(SimpleTestCase):
    """Tradução das respostas do MS para o domínio."""

    def consultar(self, resposta: object) -> AbrangenciaVigente:
        """Consulta com um cliente falso que devolve ou retorna a resposta.

        Args:
            resposta: Corpo devolvido ou exceção retornada pelo cliente.
        """
        cliente = MagicMock(spec=ClienteAbrangencia)
        if isinstance(resposta, Exception):
            cliente.buscar_nivel_acesso_vigente.side_effect = resposta
        else:
            cliente.buscar_nivel_acesso_vigente.return_value = resposta
        abrangencia = ServicoAbrangencia(cliente).obter_vigente(LOGIN, PERFIL)
        cliente.buscar_nivel_acesso_vigente.assert_called_once_with(
            LOGIN, PERFIL
        )
        return abrangencia

    def assert_indisponivel(self, resposta: object) -> None:
        """Confere que a resposta vira o erro de abrangência indisponível.

        Args:
            resposta: Corpo devolvido ou exceção retornada pelo cliente.
        """
        with self.assertRaises(ErroDominio) as erro:
            self.consultar(resposta)
        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )
        self.assertEqual(
            erro.exception.mensagem, MENSAGEM_ABRANGENCIA_INDISPONIVEL
        )

    def test_monta_a_abrangencia_da_resposta_valida(self) -> None:
        """Devolve o nível, as DREs e os pares de UE da resposta."""
        abrangencia = self.consultar(
            {
                "tipo": 2,
                "dres": ["108100"],
                "ues": [{"dre_codigo": "108200", "ue_codigo": "094765"}],
            }
        )
        self.assertEqual(
            abrangencia,
            AbrangenciaVigente(
                TipoNivelAcesso.DRE,
                frozenset({"108100"}),
                frozenset({("108200", "094765")}),
            ),
        )

    def test_404_com_texto_nega_permissao(self) -> None:
        """Repassa ao usuário o texto do MS como permissão negada."""
        texto = "O login não possui este perfil."
        with self.assertRaises(ErroDominio) as erro:
            self.consultar(erro_http(404, texto))
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(erro.exception.mensagem, texto)

    def test_404_sem_texto_fica_indisponivel(self) -> None:
        """Trata 404 sem corpo, com objeto ou com texto vazio como falha."""
        for corpo in (SEM_CORPO, {"detail": "x"}, ""):
            with self.subTest(corpo=corpo):
                self.assert_indisponivel(erro_http(404, corpo))

    def test_falhas_do_ms_ficam_indisponiveis(self) -> None:
        """Trata outros status, erro de rede e circuito aberto como falha."""
        for falha in (
            erro_http(400, "x"),
            erro_http(500),
            httpx.ConnectTimeout("tempo esgotado"),
            httpx.ConnectError("circuito aberto"),
        ):
            with self.subTest(falha=type(falha).__name__):
                self.assert_indisponivel(falha)

    def test_resposta_que_nao_e_json_fica_indisponivel(self) -> None:
        """Avisa no log quando o corpo da resposta 200 não é JSON."""
        with self.assertLogs("apps.abrangencia.services", "WARNING"):
            self.assert_indisponivel(json.JSONDecodeError("x", "<html>", 0))

    def test_resposta_recusada_fica_indisponivel(self) -> None:
        """Avisa no log os campos recusados, sem o login."""
        with self.assertLogs("apps.abrangencia.services", "WARNING") as logs:
            self.assert_indisponivel({"tipo": 4, "dres": [], "ues": []})
        self.assertIn("tipo", logs.output[0])
        self.assertNotIn(LOGIN, logs.output[0])

    @override_settings(
        APIS_EXTERNAS={"abrangencia": {"URL": "", "API_KEY": ""}}
    )
    def test_sem_configuracao_falha_so_na_consulta(self) -> None:
        """Cria o serviço sem cliente e só falha ao consultar."""
        servico = ServicoAbrangencia()
        with (
            self.assertLogs("apps.abrangencia.client", "WARNING"),
            self.assertRaises(ErroDominio) as erro,
        ):
            servico.obter_vigente(LOGIN, PERFIL)
        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )
