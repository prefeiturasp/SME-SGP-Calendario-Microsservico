"""Testes das views do app calendario."""

from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.abrangencia.constants import TipoNivelAcesso
from apps.calendario.constants import (
    PAGINACAO_INVALIDA,
    TIPO_CALENDARIO_INVALIDO,
)
from apps.calendario.erros import (
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS,
    CODIGO_SEMESTRE_NAO_PERMITIDO,
    CODIGO_SEMESTRE_OBRIGATORIO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
    MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS,
    MENSAGEM_SEMESTRE_NAO_PERMITIDO,
    MENSAGEM_SEMESTRE_OBRIGATORIO,
)
from apps.calendario.exceptions import TipoCalendarioError
from apps.core.tests.usuarios import USUARIO_TESTE, autenticar_usuario

_CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"
_CODIGO_MODALIDADE = "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
_URL_LISTA = "/api/v1/calendarios/tipos"
_URL_DETALHE = f"/api/v1/calendarios/tipos/{_CODIGO_TIPO}"
_URL_EXCLUIR = "/api/v1/calendarios/tipos/excluir"
_URL_MODALIDADES = "/api/v1/calendarios/modalidades"
_SERVICO = "apps.calendario.api.views.ServicoTipoCalendario"
_SERVICO_MODALIDADE = "apps.calendario.api.views.ServicoModalidade"


def _tipo_calendario(**alteracoes: object) -> dict[str, object]:
    """Cria um tipo de calendário no formato devolvido pelo service.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em snake_case.
    """
    dados: dict[str, object] = {
        "id": 1,
        "codigo_uuid": UUID(_CODIGO_TIPO),
        "ano_letivo": 2026,
        "nome": "Calendário anual",
        "situacao": True,
        "migrado": False,
        "semestre": None,
        "modalidade_id": 1,
        "modalidade_codigo_uuid": UUID(_CODIGO_MODALIDADE),
        "periodo": 1,
        "criado_em": datetime(2026, 1, 5, 11, tzinfo=UTC),
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
        "excluido": False,
    }
    dados.update(alteracoes)
    return dados


def _item_esperado(**alteracoes: object) -> dict[str, object]:
    """Cria o item da listagem esperado na resposta.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Item no formato do contrato da API.
    """
    item: dict[str, object] = {
        "codigo_uuid": _CODIGO_TIPO,
        "nome": "Calendário anual",
        "ano_letivo": 2026,
        "periodo": 1,
        "descricao_periodo": "Anual",
        "modalidade": _CODIGO_MODALIDADE,
        "semestre": None,
        "migrado": False,
        "situacao": True,
    }
    item.update(alteracoes)
    return item


def _detalhe_esperado(**alteracoes: object) -> dict[str, object]:
    """Cria o detalhe esperado na resposta.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Detalhe no formato do contrato da API.
    """
    detalhe = _item_esperado(
        possui_eventos=False,
        criado_em="2026-01-05T08:00:00-03:00",
        criado_por="Sistema",
        criado_rf="0",
        alterado_em=None,
        alterado_por=None,
        alterado_rf=None,
    )
    detalhe.update(alteracoes)
    return detalhe


def _pagina(
    itens: list[dict[str, object]],
    total_itens: int,
) -> dict[str, object]:
    """Cria a resposta paginada devolvida pelo service.

    Args:
        itens: Itens da página.
        total_itens: Quantidade total de registros.

    Returns:
        Dicionário no formato de ``RespostaPaginada``.
    """
    return {
        "itens": itens,
        "tamanho_pagina": 10,
        "total_itens": total_itens,
        "pagina_atual": 0,
    }


def _cadastro(**alteracoes: object) -> dict[str, object]:
    """Cria o payload de cadastro no formato enviado pelo front.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em snake_case.
    """
    dados: dict[str, object] = {
        "ano_letivo": 2026,
        "nome": "Calendário EJA 2026",
        "modalidade": _CODIGO_MODALIDADE,
        "periodo": 2,
        "situacao": True,
        "semestre": 1,
    }
    dados.update(alteracoes)
    return dados


_DADOS_ESPERADOS = {
    "ano_letivo": 2026,
    "nome": "Calendário EJA 2026",
    "modalidade": UUID(_CODIGO_MODALIDADE),
    "periodo": 2,
    "situacao": True,
    "semestre": 1,
}

_MENSAGENS_OBRIGATORIAS = [
    "O campo Ano Letivo é obrigatório",
    "O campo Nome do Calendário é obrigatório",
    "A Modalidade é obrigatória.",
    "O Período é obrigatório.",
    "O campo Situação é obrigatório",
]


class TestTiposCalendarioViewListar(SimpleTestCase):
    """Valida o contrato HTTP da listagem de tipos de calendário."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a operação."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    def test_rota(self) -> None:
        """A rota da listagem não tem barra final."""
        self.assertEqual(reverse("tipo-calendario-lista"), _URL_LISTA)

    @patch(_SERVICO)
    def test_lista_tipos_de_calendario(self, servico: MagicMock) -> None:
        """Devolve só os campos do contrato e os dados da paginação."""
        servico.return_value.listar.return_value = _pagina(
            [_tipo_calendario()], 1
        )

        resposta = self.client.get(_URL_LISTA)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {
                "itens": [_item_esperado()],
                "tamanho_pagina": 10,
                "total_itens": 1,
                "pagina_atual": 1,
            },
        )

    @patch(_SERVICO)
    def test_lista_vazia(self, servico: MagicMock) -> None:
        """Sem registros, devolve a lista vazia e o total zero."""
        servico.return_value.listar.return_value = _pagina([], 0)

        resposta = self.client.get(_URL_LISTA)

        self.assertEqual(
            resposta.json(),
            {
                "itens": [],
                "tamanho_pagina": 10,
                "total_itens": 0,
                "pagina_atual": 1,
            },
        )

    @patch(_SERVICO)
    def test_converte_pagina_para_o_service(self, servico: MagicMock) -> None:
        """A página começa em 1 na API e em 0 no service."""
        servico.return_value.listar.return_value = _pagina([], 0)

        resposta = self.client.get(
            _URL_LISTA, {"pagina_atual": 3, "tamanho_pagina": 5}
        )

        servico.return_value.listar.assert_called_once_with(2, 5)
        self.assertEqual(resposta.json()["pagina_atual"], 3)

    @patch(_SERVICO)
    def test_usa_paginacao_padrao(self, servico: MagicMock) -> None:
        """Sem parâmetros, pede a primeira página com 10 registros."""
        servico.return_value.listar.return_value = _pagina([], 0)

        self.client.get(_URL_LISTA)

        servico.return_value.listar.assert_called_once_with(0, 10)

    @patch(_SERVICO)
    def test_rejeita_paginacao_invalida(self, servico: MagicMock) -> None:
        """Responde 400 sem chamar o service quando a paginação é inválida."""
        casos = [
            {"pagina_atual": "0"},
            {"pagina_atual": "abc"},
            {"tamanho_pagina": "0"},
            {"tamanho_pagina": "101"},
        ]
        for parametros in casos:
            with self.subTest(parametros=parametros):
                resposta = self.client.get(_URL_LISTA, parametros)

                self.assertEqual(resposta.status_code, 400)
                corpo = resposta.json()
                self.assertEqual(corpo["codigo"], PAGINACAO_INVALIDA)
                campo = next(iter(parametros))
                self.assertTrue(corpo["mensagens"][0].startswith(campo))

        servico.return_value.listar.assert_not_called()


class TestTiposCalendarioViewCadastrar(SimpleTestCase):
    """Valida o contrato HTTP do cadastro de tipo de calendário."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a operação."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    @patch(_SERVICO)
    def test_cadastra_tipo_de_calendario(self, servico: MagicMock) -> None:
        """Responde 201 com o registro criado e a rota no ``Location``."""
        servico.return_value.inserir.return_value = _tipo_calendario()

        resposta = self.client.post(_URL_LISTA, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta["Location"], _URL_DETALHE)
        self.assertEqual(resposta.json(), _detalhe_esperado())

    @patch(_SERVICO)
    def test_envia_os_dados_ao_service(self, servico: MagicMock) -> None:
        """Converte o payload e chama o service uma vez."""
        servico.return_value.inserir.return_value = _tipo_calendario()

        self.client.post(_URL_LISTA, _cadastro(), format="json")

        servico.return_value.inserir.assert_called_once_with(
            _DADOS_ESPERADOS, usuario=USUARIO_TESTE.auditoria
        )

    @patch(_SERVICO)
    def test_rejeita_dados_invalidos(self, servico: MagicMock) -> None:
        """Responde 400 com todas as mensagens, sem chamar o service."""
        resposta = self.client.post(_URL_LISTA, {}, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": TIPO_CALENDARIO_INVALIDO,
                "mensagens": _MENSAGENS_OBRIGATORIAS,
            },
        )
        servico.return_value.inserir.assert_not_called()

    @patch(_SERVICO)
    def test_converte_erros_do_service(self, servico: MagicMock) -> None:
        """Os erros de negócio do service saem no formato padronizado."""
        casos = [
            (
                CODIGO_MODALIDADE_INVALIDA,
                MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
                400,
            ),
            (
                CODIGO_SEMESTRE_OBRIGATORIO,
                MENSAGEM_SEMESTRE_OBRIGATORIO,
                400,
            ),
            (
                CODIGO_SEMESTRE_NAO_PERMITIDO,
                MENSAGEM_SEMESTRE_NAO_PERMITIDO,
                400,
            ),
            (CODIGO_NOME_DUPLICADO, MENSAGEM_NOME_DUPLICADO, 409),
        ]
        for codigo, mensagem, status_code in casos:
            with self.subTest(codigo=codigo):
                servico.return_value.inserir.side_effect = TipoCalendarioError(
                    codigo, mensagem
                )

                resposta = self.client.post(
                    _URL_LISTA, _cadastro(), format="json"
                )

                self.assertEqual(resposta.status_code, status_code)
                self.assertEqual(
                    resposta.json(),
                    {"codigo": codigo, "mensagens": [mensagem]},
                )


class TestTipoCalendarioDetalheViewObter(SimpleTestCase):
    """Valida o contrato HTTP da consulta de tipo de calendário."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a operação."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    def test_rota(self) -> None:
        """A rota do detalhe recebe o código e não tem barra final."""
        self.assertEqual(
            reverse(
                "tipo-calendario-detalhe",
                kwargs={"codigo_uuid": UUID(_CODIGO_TIPO)},
            ),
            _URL_DETALHE,
        )

    @patch(_SERVICO)
    def test_obtem_tipo_de_calendario(self, servico: MagicMock) -> None:
        """Devolve o detalhe e chama o service com o código da rota."""
        servico.return_value.obter_por_uuid.return_value = _tipo_calendario(
            possui_eventos=True
        )

        resposta = self.client.get(_URL_DETALHE)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(), _detalhe_esperado(possui_eventos=True)
        )
        servico.return_value.obter_por_uuid.assert_called_once_with(
            UUID(_CODIGO_TIPO)
        )

    @patch(_SERVICO)
    def test_nao_encontrado(self, servico: MagicMock) -> None:
        """Converte o erro de não encontrado do service em 404."""
        servico.return_value.obter_por_uuid.side_effect = TipoCalendarioError(
            CODIGO_NAO_ENCONTRADO, MENSAGEM_NAO_ENCONTRADO
        )

        resposta = self.client.get(_URL_DETALHE)

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_NAO_ENCONTRADO,
                "mensagens": [MENSAGEM_NAO_ENCONTRADO],
            },
        )

    @patch(_SERVICO)
    def test_codigo_invalido(self, servico: MagicMock) -> None:
        """Um código que não é uuid não casa com a rota e responde 404."""
        for codigo in ["abc", "1"]:
            with self.subTest(codigo=codigo):
                resposta = self.client.get(f"{_URL_LISTA}/{codigo}")

                self.assertEqual(resposta.status_code, 404)

        servico.return_value.obter_por_uuid.assert_not_called()


class TestTipoCalendarioDetalheViewAlterar(SimpleTestCase):
    """Valida o contrato HTTP da alteração de tipo de calendário."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a operação."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    @patch(_SERVICO)
    def test_altera_tipo_de_calendario(self, servico: MagicMock) -> None:
        """Responde 200 com o registro alterado e a auditoria."""
        servico.return_value.atualizar.return_value = _tipo_calendario(
            nome="Calendário anual 2026",
            situacao=False,
            possui_eventos=True,
            alterado_em=datetime(2026, 11, 23, 13, tzinfo=UTC),
            alterado_por="Sistema",
            alterado_rf="0",
        )

        resposta = self.client.put(_URL_DETALHE, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            _detalhe_esperado(
                nome="Calendário anual 2026",
                situacao=False,
                possui_eventos=True,
                alterado_em="2026-11-23T10:00:00-03:00",
                alterado_por="Sistema",
                alterado_rf="0",
            ),
        )

    @patch(_SERVICO)
    def test_envia_o_codigo_da_rota_ao_service(
        self, servico: MagicMock
    ) -> None:
        """Usa o código da rota, ignora o do corpo e chama o service."""
        servico.return_value.atualizar.return_value = _tipo_calendario()
        outro_codigo = "00000000-0000-4000-8000-000000000000"

        self.client.put(
            _URL_DETALHE, _cadastro(codigo_uuid=outro_codigo), format="json"
        )

        servico.return_value.atualizar.assert_called_once_with(
            UUID(_CODIGO_TIPO),
            _DADOS_ESPERADOS,
            usuario=USUARIO_TESTE.auditoria,
        )

    @patch(_SERVICO)
    def test_rejeita_dados_invalidos(self, servico: MagicMock) -> None:
        """Responde 400 com todas as mensagens, sem chamar o service."""
        resposta = self.client.put(_URL_DETALHE, {}, format="json")

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": TIPO_CALENDARIO_INVALIDO,
                "mensagens": _MENSAGENS_OBRIGATORIAS,
            },
        )
        servico.return_value.atualizar.assert_not_called()

    @patch(_SERVICO)
    def test_converte_erros_do_service(self, servico: MagicMock) -> None:
        """Os erros de negócio do service saem no formato padronizado."""
        casos = [
            (CODIGO_NAO_ENCONTRADO, MENSAGEM_NAO_ENCONTRADO, 404),
            (
                CODIGO_MODALIDADE_INVALIDA,
                MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
                400,
            ),
            (
                CODIGO_SEMESTRE_OBRIGATORIO,
                MENSAGEM_SEMESTRE_OBRIGATORIO,
                400,
            ),
            (CODIGO_NOME_DUPLICADO, MENSAGEM_NOME_DUPLICADO, 409),
        ]
        for codigo, mensagem, status_code in casos:
            with self.subTest(codigo=codigo):
                servico.return_value.atualizar.side_effect = (
                    TipoCalendarioError(codigo, mensagem)
                )

                resposta = self.client.put(
                    _URL_DETALHE, _cadastro(), format="json"
                )

                self.assertEqual(resposta.status_code, status_code)
                self.assertEqual(
                    resposta.json(),
                    {"codigo": codigo, "mensagens": [mensagem]},
                )


class TestTiposCalendarioExcluirView(SimpleTestCase):
    """Valida o contrato HTTP da exclusão em lote."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a operação."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    def test_schema_documenta_corpo_da_exclusao(self) -> None:
        """Expõe a lista de UUIDs como corpo obrigatório no OpenAPI."""
        resposta = self.client.get(reverse("schema"), {"format": "json"})

        operacao = resposta.json()["paths"][_URL_EXCLUIR]["delete"]
        corpo = operacao["requestBody"]
        self.assertTrue(corpo["required"])
        self.assertEqual(
            corpo["content"]["application/json"]["schema"],
            {"$ref": "#/components/schemas/TipoCalendarioExcluir"},
        )

    def _excluir(self, codigos_uuid: object) -> Any:
        """Envia uma requisição de exclusão com o valor informado."""
        corpo = {} if codigos_uuid is None else {"codigos_uuid": codigos_uuid}
        return self.client.delete(_URL_EXCLUIR, corpo, format="json")

    def _assert_corpo_invalido(self, codigos_uuid: object) -> None:
        """Confere a resposta padronizada para um corpo inválido."""
        resposta = self._excluir(codigos_uuid)
        self.assertEqual(resposta.status_code, 400)
        self.assertDictEqual(
            resposta.json(),
            {
                "codigo": CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS,
                "mensagens": [MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS],
            },
        )

    @patch(_SERVICO)
    def test_exclui_tipos_de_calendario(self, servico: MagicMock) -> None:
        """Responde 204 e repassa os UUIDs ao service."""
        resposta = self._excluir([_CODIGO_TIPO])

        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(resposta.content, b"")
        servico.return_value.excluir_por_codigos_uuid.assert_called_once_with(
            codigos_uuid=[UUID(_CODIGO_TIPO)],
            usuario=USUARIO_TESTE.auditoria,
        )

    @patch(_SERVICO)
    def test_recusa_corpo_invalido(self, servico: MagicMock) -> None:
        """Recusa lista ausente, vazia, malformada ou acima do limite."""
        casos: tuple[object, ...] = (
            None,
            [],
            ["invalido"],
            [_CODIGO_TIPO] * 101,
        )
        for codigos_uuid in casos:
            with self.subTest(codigos_uuid=str(codigos_uuid)[:40]):
                self._assert_corpo_invalido(codigos_uuid)
        servico.return_value.excluir_por_codigos_uuid.assert_not_called()

    @patch(_SERVICO)
    def test_exclusao_bloqueada_por_eventos(self, servico: MagicMock) -> None:
        """Devolve 409 quando algum tipo possui eventos."""
        servico.return_value.excluir_por_codigos_uuid.side_effect = (
            TipoCalendarioError(
                CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            )
        )

        resposta = self._excluir([_CODIGO_TIPO])

        self.assertEqual(resposta.status_code, 409)


class TestModalidadesView(SimpleTestCase):
    """Valida o contrato HTTP da listagem de modalidades."""

    def setUp(self) -> None:
        """Autentica o cliente para testar a consulta."""
        self.client = APIClient()
        autenticar_usuario(self.client)

    def test_rota(self) -> None:
        """A rota das modalidades não tem barra final."""
        self.assertEqual(reverse("modalidade-lista"), _URL_MODALIDADES)

    @patch(_SERVICO_MODALIDADE)
    def test_lista_modalidades(self, servico: MagicMock) -> None:
        """Devolve a identificação e as configurações da modalidade."""
        servico.return_value.listar.return_value = _pagina(
            [
                {
                    "id": 2,
                    "descricao": "EJA",
                    "codigo_uuid": UUID(_CODIGO_MODALIDADE),
                    "exigir_semestre": True,
                }
            ],
            1,
        )

        resposta = self.client.get(
            _URL_MODALIDADES, {"pagina_atual": 2, "tamanho_pagina": 5}
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {
                "itens": [
                    {
                        "descricao": "EJA",
                        "codigo_uuid": _CODIGO_MODALIDADE,
                        "exigir_semestre": True,
                    }
                ],
                "tamanho_pagina": 10,
                "total_itens": 1,
                "pagina_atual": 2,
            },
        )
        servico.return_value.listar.assert_called_once_with(1, 5)

    @patch(_SERVICO_MODALIDADE)
    def test_rejeita_paginacao_invalida(self, servico: MagicMock) -> None:
        """Responde 400 sem chamar o service quando a paginação é inválida."""
        resposta = self.client.get(_URL_MODALIDADES, {"pagina_atual": "0"})

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["codigo"], PAGINACAO_INVALIDA)
        servico.return_value.listar.assert_not_called()


@override_settings(API_KEY="chave-de-teste", API_KEY_HEADER="X-API-Key")
class ViewsDiasLetivosBase(SimpleTestCase):
    """Testa o cliente autenticado e o serviço substituído."""

    def setUp(self) -> None:
        """Autentica o cliente e substitui o serviço."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)
        patcher = patch(_SERVICO)
        self.addCleanup(patcher.stop)
        self.servico: MagicMock = patcher.start().return_value


class DiasLetivosTest(ViewsDiasLetivosBase):
    """Valida a rota do total de dias letivos."""

    def test_devolve_total_com_abrangencia_e_codigos(self) -> None:
        """Retorna calendário, abrangência, DRE e UE e retorna o total."""
        autenticar_usuario(
            self.cliente, nivel_acesso=TipoNivelAcesso.DRE, dres=("108100",)
        )
        self.servico.consultar_dias_letivos.return_value = {
            "dias": 198,
            "esta_abaixo_permitido": True,
        }

        resposta = self.cliente.get(
            reverse("tipo-calendario-dias-letivos", args=[_CODIGO_TIPO]),
            {"dre_codigo": "108100", "ue_codigo": "019715"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(), {"dias": 198, "esta_abaixo_permitido": True}
        )
        codigo, abrangencia, dre, ue = (
            self.servico.consultar_dias_letivos.call_args.args
        )
        self.assertEqual(codigo, UUID(_CODIGO_TIPO))
        self.assertEqual(abrangencia.dres, frozenset({"108100"}))
        self.assertEqual((dre, ue), ("108100", "019715"))

    def test_ue_sem_dre(self) -> None:
        """Pede a DRE quando só a UE é informada."""
        resposta = self.cliente.get(
            reverse("tipo-calendario-dias-letivos", args=[_CODIGO_TIPO]),
            {"ue_codigo": "019715"},
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json()["erros"][0]["mensagem"], "Informe a DRE da UE."
        )
        self.servico.consultar_dias_letivos.assert_not_called()

    def test_calendario_inexistente(self) -> None:
        """Converte o erro de não encontrado."""
        self.servico.consultar_dias_letivos.side_effect = TipoCalendarioError(
            CODIGO_NAO_ENCONTRADO, MENSAGEM_NAO_ENCONTRADO
        )

        resposta = self.cliente.get(
            reverse("tipo-calendario-dias-letivos", args=[_CODIGO_TIPO])
        )

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": CODIGO_NAO_ENCONTRADO,
                "mensagens": [MENSAGEM_NAO_ENCONTRADO],
            },
        )
