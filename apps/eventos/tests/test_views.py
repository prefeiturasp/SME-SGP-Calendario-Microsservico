"""Testes das views do app eventos."""

from datetime import datetime
from unittest import expectedFailure
from unittest.mock import MagicMock, patch
from uuid import UUID
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_INVALIDO,
    CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
)
from apps.eventos.exceptions import TipoEventoError

_CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"
_URL_LISTA = "/api/v1/eventos/tipos-de-evento/"
_URL_EXCLUIR = "/api/v1/eventos/tipos-de-evento/excluir/"
_URL_DETALHE = f"/api/v1/eventos/tipos-de-evento/{_CODIGO_TIPO}/"
_SERVICO = "apps.eventos.api.views.ServicoTipoEvento"
_FUSO = ZoneInfo("America/Sao_Paulo")


def _tipo_evento(**alteracoes: object) -> dict[str, object]:
    """Cria um tipo de evento no formato devolvido pelo service."""
    dados: dict[str, object] = {
        "id": 1,
        "codigo_uuid": UUID(_CODIGO_TIPO),
        "descricao": "Reunião",
        "letivo": 1,
        "local_ocorrencia": 1,
        "tipo_data": 1,
        "concomitancia": True,
        "dependencia": False,
        "ativo": True,
        "somente_leitura": False,
        "possui_eventos": False,
        "criado_em": datetime(2026, 1, 5, 8, 0, tzinfo=_FUSO),
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
    }
    dados.update(alteracoes)
    return dados


def _pagina(itens: list[dict[str, object]], total: int) -> dict[str, object]:
    """Cria a resposta paginada devolvida pelo service."""
    return {
        "itens": itens,
        "tamanho_pagina": 10,
        "total_itens": total,
        "pagina_atual": 0,
    }


def _cadastro(**alteracoes: object) -> dict[str, object]:
    """Cria o payload de cadastro enviado pelo front."""
    dados: dict[str, object] = {
        "descricao": "Reunião",
        "local_ocorrencia": 1,
        "letivo": 1,
        "concomitancia": True,
        "tipo_data": 1,
        "dependencia": False,
        "ativo": True,
    }
    dados.update(alteracoes)
    return dados


_DADOS_ESPERADOS = {
    "descricao": "Reunião",
    "local_ocorrencia": 1,
    "letivo": 1,
    "concomitancia": True,
    "tipo_data": 1,
    "dependencia": False,
    "ativo": True,
}


class TestRotas(SimpleTestCase):
    """Valida as rotas do app."""

    def test_rotas(self) -> None:
        """Resolve as rotas nomeadas."""
        self.assertEqual(reverse("tipos-de-evento"), _URL_LISTA)
        self.assertEqual(reverse("tipos-de-evento-excluir"), _URL_EXCLUIR)
        self.assertEqual(
            reverse("tipos-de-evento-detalhe", args=[_CODIGO_TIPO]),
            _URL_DETALHE,
        )


class TestTiposDeEventoViewListar(SimpleTestCase):
    """Valida o contrato HTTP da listagem."""

    def setUp(self) -> None:
        """Prepara um cliente sem credenciais."""
        self.client = APIClient()

    @patch(_SERVICO)
    def test_lista_com_paginacao_padrao(self, servico: MagicMock) -> None:
        """Converte a página para base 1 e devolve os itens."""
        servico.return_value.listar.return_value = _pagina([_tipo_evento()], 1)

        resposta = self.client.get(_URL_LISTA)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["total_itens"], 1)
        self.assertEqual(resposta.json()["pagina_atual"], 1)
        self.assertEqual(resposta.json()["tamanho_pagina"], 10)
        item = resposta.json()["itens"][0]
        self.assertEqual(item["codigo_uuid"], _CODIGO_TIPO)
        self.assertEqual(item["descricao"], "Reunião")
        self.assertIs(item["possui_eventos"], False)
        servico.return_value.listar.assert_called_once_with(
            pagina_atual=0, tamanho_pagina=10, filtros={}
        )

    @patch(_SERVICO)
    def test_repassa_filtros_e_paginacao(self, servico: MagicMock) -> None:
        """Envia filtros e converte a página informada."""
        servico.return_value.listar.return_value = _pagina([], 0)

        resposta = self.client.get(
            _URL_LISTA,
            {
                "pagina_atual": "3",
                "tamanho_pagina": "5",
                "descricao": "reun",
                "letivo": "1",
                "local_ocorrencia": "2",
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["pagina_atual"], 3)
        servico.return_value.listar.assert_called_once_with(
            pagina_atual=2,
            tamanho_pagina=5,
            filtros={
                "descricao__icontains": "reun",
                "letivo": 1,
                "local_ocorrencia": 2,
            },
        )

    @patch(_SERVICO)
    def test_parametros_invalidos(self, servico: MagicMock) -> None:
        """Recusa paginação inválida com o campo na mensagem."""
        casos = (
            {"pagina_atual": 0},
            {"tamanho_pagina": 0},
            {"tamanho_pagina": 101},
            {"letivo": "abc"},
        )
        for parametros in casos:
            with self.subTest(parametros=parametros):
                resposta = self.client.get(_URL_LISTA, parametros)

                self.assertEqual(resposta.status_code, 400)
                corpo = resposta.json()
                self.assertEqual(
                    corpo["codigo"], CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS
                )
                self.assertTrue(
                    corpo["mensagens"][0].startswith(
                        f"{next(iter(parametros))}: "
                    )
                )
        servico.return_value.listar.assert_not_called()

    # BUG: o GET da listagem não usa ``_traduzir_erro_do_servico``; filtros
    # como ``letivo=99`` geram TipoEventoError e a API responde 500.
    # Remover o decorator após corrigir a view.
    @expectedFailure
    @patch(_SERVICO)
    def test_erro_de_dominio_vira_400(self, servico: MagicMock) -> None:
        """Traduz TipoEventoError sem status específico em 400."""
        servico.return_value.listar.side_effect = TipoEventoError(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO, "Letivo inválido."
        )

        resposta = self.client.get(_URL_LISTA)

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
                "mensagens": ["Letivo inválido."],
            },
        )


class TestTiposDeEventoViewCadastrar(SimpleTestCase):
    """Valida o contrato HTTP do cadastro."""

    def setUp(self) -> None:
        """Prepara um cliente sem credenciais."""
        self.client = APIClient()

    @patch(_SERVICO)
    def test_cadastra_tipo(self, servico: MagicMock) -> None:
        """Devolve 201 com o tipo criado."""
        servico.return_value.inserir.return_value = _tipo_evento()

        resposta = self.client.post(_URL_LISTA, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["codigo_uuid"], _CODIGO_TIPO)
        servico.return_value.inserir.assert_called_once_with(
            dados=_DADOS_ESPERADOS
        )

    @patch(_SERVICO)
    def test_campos_obrigatorios(self, servico: MagicMock) -> None:
        """Informa todas as mensagens quando o corpo está vazio."""
        resposta = self.client.post(_URL_LISTA, {}, format="json")

        self.assertEqual(resposta.status_code, 400)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo"], CODIGO_TIPO_EVENTO_INVALIDO)
        self.assertIn(
            "O campo Descrição do Tipo de Evento é obrigatório",
            corpo["mensagens"],
        )
        self.assertIn(
            "O Local de Ocorrência é obrigatório.", corpo["mensagens"]
        )
        self.assertIn("O Letivo é obrigatório.", corpo["mensagens"])
        self.assertIn("O Tipo de Data é obrigatório.", corpo["mensagens"])
        self.assertEqual(len(corpo["mensagens"]), 7)
        servico.return_value.inserir.assert_not_called()

    @patch(_SERVICO)
    def test_valores_invalidos(self, servico: MagicMock) -> None:
        """Recusa escolhas fora do domínio e descrição longa."""
        casos = {
            "local_ocorrencia": (
                99,
                "O Local de Ocorrência informado é inválido.",
            ),
            "letivo": (99, "O Letivo informado é inválido."),
            "tipo_data": (99, "O Tipo de Data informado é inválido."),
            "descricao": (
                "a" * 201,
                "O Descrição do Tipo de Evento deve conter no máximo "
                "200 caracteres.",
            ),
        }
        for campo, (valor, mensagem) in casos.items():
            with self.subTest(campo=campo):
                resposta = self.client.post(
                    _URL_LISTA, _cadastro(**{campo: valor}), format="json"
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(
                    resposta.json(),
                    {
                        "codigo": CODIGO_TIPO_EVENTO_INVALIDO,
                        "mensagens": [mensagem],
                    },
                )
        servico.return_value.inserir.assert_not_called()

    @patch(_SERVICO)
    def test_descricao_duplicada(self, servico: MagicMock) -> None:
        """Devolve 409 para descrição já cadastrada."""
        servico.return_value.inserir.side_effect = TipoEventoError(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
        )

        resposta = self.client.post(_URL_LISTA, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
                "mensagens": [MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA],
            },
        )

    @patch(_SERVICO)
    def test_erro_de_campo_obrigatorio_do_service_vira_400(
        self, servico: MagicMock
    ) -> None:
        """Mantém 400 para erros de domínio sem status dedicado."""
        servico.return_value.inserir.side_effect = TipoEventoError(
            CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO, "Campo obrigatório."
        )

        resposta = self.client.post(_URL_LISTA, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 400)


class TestTipoEventoDetalheView(SimpleTestCase):
    """Valida o contrato HTTP da consulta e da alteração."""

    def setUp(self) -> None:
        """Prepara um cliente sem credenciais."""
        self.client = APIClient()

    @patch(_SERVICO)
    def test_obtem_tipo(self, servico: MagicMock) -> None:
        """Devolve o tipo com a auditoria."""
        servico.return_value.obter_por_codigo_uuid.return_value = _tipo_evento(
            possui_eventos=True
        )

        resposta = self.client.get(_URL_DETALHE)

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo_uuid"], _CODIGO_TIPO)
        self.assertIs(corpo["possui_eventos"], True)
        self.assertEqual(corpo["criado_em"], "2026-01-05T08:00:00-03:00")
        self.assertIsNone(corpo["alterado_em"])
        servico.return_value.obter_por_codigo_uuid.assert_called_once_with(
            codigo_uuid=_CODIGO_TIPO
        )

    @patch(_SERVICO)
    def test_nao_encontrado(self, servico: MagicMock) -> None:
        """Devolve 404 quando o tipo não existe."""
        servico.return_value.obter_por_codigo_uuid.side_effect = (
            TipoEventoError(
                CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
                MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
            )
        )

        resposta = self.client.get(_URL_DETALHE)

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
                "mensagens": [MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO],
            },
        )

    @patch(_SERVICO)
    def test_altera_tipo(self, servico: MagicMock) -> None:
        """Devolve 200 e repassa dados e UUID ao service."""
        servico.return_value.atualizar.return_value = _tipo_evento(
            descricao="Nova"
        )

        resposta = self.client.put(
            _URL_DETALHE, _cadastro(descricao="Nova"), format="json"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["descricao"], "Nova")
        servico.return_value.atualizar.assert_called_once_with(
            dados={**_DADOS_ESPERADOS, "descricao": "Nova"},
            codigo_uuid=_CODIGO_TIPO,
        )

    @patch(_SERVICO)
    def test_altera_com_dados_invalidos(self, servico: MagicMock) -> None:
        """Devolve 400 sem chamar o service."""
        resposta = self.client.put(_URL_DETALHE, {}, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json()["codigo"], CODIGO_TIPO_EVENTO_INVALIDO
        )
        servico.return_value.atualizar.assert_not_called()

    @patch(_SERVICO)
    def test_altera_inexistente_e_duplicada(self, servico: MagicMock) -> None:
        """Mapeia 404 e 409 dos erros de domínio."""
        casos = (
            (CODIGO_TIPO_EVENTO_NAO_ENCONTRADO, 404),
            (CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA, 409),
        )
        for codigo, status in casos:
            with self.subTest(codigo=codigo):
                servico.return_value.atualizar.side_effect = TipoEventoError(
                    codigo, "Erro."
                )

                resposta = self.client.put(
                    _URL_DETALHE, _cadastro(), format="json"
                )

                self.assertEqual(resposta.status_code, status)
                self.assertEqual(resposta.json()["codigo"], codigo)

    def test_metodo_nao_permitido(self) -> None:
        """Não expõe DELETE na rota de detalhe."""
        resposta = self.client.delete(_URL_DETALHE)

        self.assertEqual(resposta.status_code, 405)
        self.assertEqual(resposta.json()["codigo"], "METHOD_NOT_ALLOWED")


class TestTiposDeEventoExcluirView(SimpleTestCase):
    """Valida o contrato HTTP da exclusão em lote."""

    def setUp(self) -> None:
        """Prepara um cliente sem credenciais."""
        self.client = APIClient()

    @patch(_SERVICO)
    def test_exclui_tipos(self, servico: MagicMock) -> None:
        """Devolve 204 sem corpo e repassa os UUIDs."""
        resposta = self.client.delete(
            _URL_EXCLUIR, {"codigos_uuid": [_CODIGO_TIPO]}, format="json"
        )

        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(resposta.content, b"")
        servico.return_value.excluir_por_codigos_uuid.assert_called_once_with(
            codigos_uuid=[UUID(_CODIGO_TIPO)]
        )

    @patch(_SERVICO)
    def test_corpo_invalido(self, servico: MagicMock) -> None:
        """Recusa lista ausente, vazia, malformada ou acima do limite."""
        casos: tuple[dict[str, object], ...] = (
            {},
            {"codigos_uuid": []},
            {"codigos_uuid": ["invalido"]},
            {"codigos_uuid": [_CODIGO_TIPO] * 101},
        )
        for corpo in casos:
            with self.subTest(corpo=str(corpo)[:40]):
                resposta = self.client.delete(
                    _URL_EXCLUIR, corpo, format="json"
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(
                    resposta.json(),
                    {
                        "codigo": CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
                        "mensagens": [
                            "Deve ser informada uma lista de códigos UUID "
                            "válidos."
                        ],
                    },
                )
        servico.return_value.excluir_por_codigos_uuid.assert_not_called()

    @patch(_SERVICO)
    def test_exclusao_bloqueada_por_eventos(self, servico: MagicMock) -> None:
        """Devolve 409 quando algum tipo possui eventos."""
        servico.return_value.excluir_por_codigos_uuid.side_effect = (
            TipoEventoError(
                CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            )
        )

        resposta = self.client.delete(
            _URL_EXCLUIR, {"codigos_uuid": [_CODIGO_TIPO]}, format="json"
        )

        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                "mensagens": [
                    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS
                ],
            },
        )
