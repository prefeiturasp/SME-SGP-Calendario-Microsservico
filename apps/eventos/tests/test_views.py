"""Testes das views do app eventos."""

from datetime import date, datetime
from unittest.mock import MagicMock, patch
from uuid import UUID
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import ABRANGENCIA_SME
from apps.core.excecoes import ErroDominio
from apps.core.tests.usuarios import USUARIO_TESTE, autenticar_usuario
from apps.eventos.constants import (
    MENSAGEM_EVENTO_ALTERADO,
    MENSAGEM_EVENTO_CADASTRADO,
    MENSAGEM_EVENTOS_EXCLUIDOS,
)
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
    CodigoErroEvento,
)
from apps.eventos.exceptions import TipoEventoError
from apps.motor_dias_letivos.dominio.resultados import Violacao

SERVICO = "apps.eventos.api.views.ServicoEvento"
CORPO = {
    "tipo_calendario_id": 1,
    "tipo_evento_id": 2,
    "nome": "Evento de teste",
    "data_inicio": "2026-03-10",
}

_CODIGO_EVENTO = "00000000-0000-0000-0000-000000000005"


@override_settings(API_KEY="chave-de-teste", API_KEY_HEADER="X-API-Key")
class ViewsEventoBase(SimpleTestCase):
    """Prepara o cliente autenticado e o serviço substituído."""

    def setUp(self) -> None:
        """Autentica o cliente e substitui o serviço."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)
        patcher = patch(SERVICO)
        self.addCleanup(patcher.stop)
        self.servico: MagicMock = patcher.start().return_value
        self.servico.eh_feriado.return_value = False


class AutenticacaoTest(ViewsEventoBase):
    """Confere a exigência de Bearer."""

    def test_api_key_sozinha_recebe_401(self) -> None:
        """Nenhuma rota de eventos é pública."""
        cliente = APIClient()
        cliente.credentials(HTTP_X_API_KEY="chave-de-teste")

        self.assertEqual(
            cliente.get(reverse("eventos-lista")).status_code, 401
        )
        self.assertEqual(
            cliente.get(
                reverse("eventos-detalhe", args=[_CODIGO_EVENTO])
            ).status_code,
            401,
        )


class ListarTest(ViewsEventoBase):
    """Confere a rota de lista."""

    def test_lista_com_filtros(self) -> None:
        """Repassa o filtro validado e devolve a página."""
        self.servico.listar.return_value = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 1,
        }

        resposta = self.cliente.get(
            reverse("eventos-lista"),
            {"tipo_calendario_id": "1", "data_inicio": "2026-03-01"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["total_itens"], 0)
        self.assertEqual(resposta.json()["pagina_atual"], 1)
        filtro = self.servico.listar.call_args.args[0]
        self.assertEqual(filtro["tipo_calendario_id"], 1)
        self.assertEqual(filtro["data_inicio"], date(2026, 3, 1))

    def test_lista_pelo_codigo_do_calendario_com_a_abrangencia(self) -> None:
        """Aceita o calendário por UUID e repassa a abrangência do usuário."""
        autenticar_usuario(
            self.cliente,
            nivel_acesso=TipoNivelAcesso.DRE,
            dres=("100000",),
        )
        self.servico.listar.return_value = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 1,
        }
        codigo = "00000000-0000-4000-8000-000000000011"

        resposta = self.cliente.get(
            reverse("eventos-lista"), {"tipo_calendario_uuid": codigo}
        )

        self.assertEqual(resposta.status_code, 200)
        filtro, abrangencia = self.servico.listar.call_args.args
        self.assertEqual(filtro["tipo_calendario_uuid"], UUID(codigo))
        self.assertEqual(abrangencia.nivel, TipoNivelAcesso.DRE)
        self.assertEqual(abrangencia.dres, frozenset({"100000"}))

    def test_filtro_invalido_responde_400(self) -> None:
        """Sem o calendário, o erro vem no formato padrão."""
        resposta = self.cliente.get(reverse("eventos-lista"))

        self.assertEqual(resposta.status_code, 400)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo"], "VALIDACAO")
        self.assertEqual(corpo["erros"][0]["campo"], "tipo_calendario_uuid")
        self.servico.listar.assert_not_called()

    def test_pagina_zero_responde_400(self) -> None:
        """A página começa em 1."""
        resposta = self.cliente.get(
            reverse("eventos-lista"),
            {"tipo_calendario_id": 1, "pagina_atual": 0},
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["erros"][0]["campo"], "pagina_atual")
        self.servico.listar.assert_not_called()


class CriarTest(ViewsEventoBase):
    """Confere o cadastro."""

    def test_cria_e_responde_200(self) -> None:
        """Cadastra e devolve o resultado."""
        self.servico.criar.return_value = [
            {"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}
        ]

        resposta = self.cliente.post(
            reverse("eventos-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [{"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}],
        )
        dados = self.servico.criar.call_args.args[0]
        self.assertEqual(dados["data_inicio"], date(2026, 3, 10))

    def test_evento_comum_nao_acessa_autorizacao_especifica_de_feriado(
        self,
    ) -> None:
        """O cadastro comum conserva o caminho de abrangência existente."""
        self.servico.criar.return_value = [
            {"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}
        ]
        with patch(
            "apps.eventos.api.views.abrangencia_para_inclusao_feriado"
        ) as confirmar_feriado:
            resposta = self.cliente.post(
                reverse("eventos-lista"), CORPO, format="json"
            )
        self.assertEqual(resposta.status_code, 200)
        confirmar_feriado.assert_not_called()
        self.assertEqual(
            self.servico.criar.call_args.kwargs["abrangencia"],
            ABRANGENCIA_SME,
        )

    def test_corpo_invalido_responde_400(self) -> None:
        """Corpo incompleto lista os campos com erro."""
        resposta = self.cliente.post(
            reverse("eventos-lista"), {}, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        campos = {erro["campo"] for erro in resposta.json()["erros"]}
        self.assertEqual(
            campos,
            {"tipo_evento_id", "nome", "data_inicio"},
        )

    def test_violacao_de_regra_responde_400_com_detalhes(self) -> None:
        """As violações do motor chegam em erros, com as datas."""
        self.servico.criar.side_effect = ErroDominio(
            CodigoErroEvento.VALIDACAO,
            "O evento não pôde ser salvo.",
            [
                Violacao(
                    "FERIADO_SEM_LIBERACAO", "Feriado.", (date(2026, 9, 7),)
                )
            ],
        )

        resposta = self.cliente.post(
            reverse("eventos-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json()["erros"],
            [
                {
                    "codigo": "FERIADO_SEM_LIBERACAO",
                    "mensagem": "Feriado.",
                    "datas": ["2026-09-07"],
                }
            ],
        )

    def test_confirmacao_de_data_responde_602(self) -> None:
        """A confirmação pedida pelo motor responde 602."""
        self.servico.criar.side_effect = ErroDominio(
            CodigoErroEvento.CONFIRMACAO_NECESSARIA, "Confirme a data."
        )

        resposta = self.cliente.post(
            reverse("eventos-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 602)
        self.assertEqual(
            resposta.json()["codigo"], CodigoErroEvento.CONFIRMACAO_NECESSARIA
        )


class ExcluirTest(ViewsEventoBase):
    """Confere a exclusão em lote."""

    def test_aceita_objeto_com_codigos_uuid(self) -> None:
        """O corpo no formato de objeto exclui os eventos."""
        self.servico.excluir.return_value = 2

        resposta = self.cliente.delete(
            reverse("eventos-lista"),
            {
                "codigos_uuid": [
                    "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002",
                ]
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [{"mensagem": MENSAGEM_EVENTOS_EXCLUIDOS, "sucesso": True}],
        )
        self.assertEqual(
            self.servico.excluir.call_args.args[0],
            [
                UUID("00000000-0000-0000-0000-000000000001"),
                UUID("00000000-0000-0000-0000-000000000002"),
            ],
        )

    def test_aceita_lista_pura(self) -> None:
        """O corpo como lista de códigos UUID também vale."""
        self.cliente.delete(
            reverse("eventos-lista"),
            ["00000000-0000-0000-0000-000000000001"],
            format="json",
        )

        self.assertEqual(
            self.servico.excluir.call_args.args[0],
            [UUID("00000000-0000-0000-0000-000000000001")],
        )

    def test_corpo_com_ids_responde_400(self) -> None:
        """Lista de identificadores no lugar dos códigos UUID é recusada."""
        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"ids": [1, 2]}, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        self.servico.excluir.assert_not_called()

    def test_lista_vazia_responde_400(self) -> None:
        """Sem identificadores, a exclusão é recusada."""
        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"codigos_uuid": []}, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        self.servico.excluir.assert_not_called()

    def test_evento_inexistente_responde_404(self) -> None:
        """Nenhum evento encontrado responde 404."""
        self.servico.excluir.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.delete(
            reverse("eventos-lista"),
            {"codigos_uuid": ["00000000-0000-0000-0000-000000000001"]},
            format="json",
        )

        self.assertEqual(resposta.status_code, 404)


class DetalheTest(ViewsEventoBase):
    """Confere a consulta e a alteração de um evento."""

    def test_consulta(self) -> None:
        """Devolve o detalhe do evento."""
        self.servico.obter.return_value = {
            "id": 5,
            "codigo_uuid": UUID(_CODIGO_EVENTO),
            "nome": "Evento",
            "descricao": None,
            "data_inicio": date(2026, 3, 10),
            "data_fim": date(2026, 3, 10),
            "letivo": 2,
            "pode_alterar": True,
            "pode_excluir": True,
            "pode_alterar_excluir_por_perfil_abrangencia": True,
            "recorrencia_eventos": None,
            "feriado_id": None,
            "feriado_uuid": None,
            "tipo_calendario_id": 1,
            "tipo_calendario_uuid": UUID(
                "00000000-0000-4000-8000-000000000011"
            ),
            "tipo_evento_id": 2,
            "dre_id": None,
            "ue_id": None,
            "evento_pai_id": None,
            "status": 1,
            "bimestre": [],
            "criado_em": "2026-03-01T09:00:00Z",
            "criado_por": "Fulano",
            "criado_rf": "0000001",
            "alterado_em": None,
            "alterado_por": None,
            "alterado_rf": None,
        }

        resposta = self.cliente.get(
            reverse("eventos-detalhe", args=[_CODIGO_EVENTO])
        )

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.json()
        self.assertEqual(corpo["id"], 5)
        self.assertEqual(corpo["codigo_uuid"], _CODIGO_EVENTO)
        self.assertEqual(corpo["letivo"], 2)
        self.assertIs(corpo["pode_alterar"], True)
        self.assertIsNone(corpo["recorrencia_eventos"])
        self.servico.obter.assert_called_once_with(
            UUID(_CODIGO_EVENTO), ABRANGENCIA_SME
        )

    def test_consulta_inexistente_responde_404(self) -> None:
        """Evento que não existe responde 404 no formato padrão."""
        self.servico.obter.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.get(
            reverse("eventos-detalhe", args=[_CODIGO_EVENTO])
        )

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json()["codigo"], CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )

    def test_codigo_que_nao_e_uuid_responde_404(self) -> None:
        """Código fora do formato UUID não chega ao serviço."""
        resposta = self.cliente.get(f"{reverse('eventos-lista')}123/")

        self.assertEqual(resposta.status_code, 404)
        self.servico.obter.assert_not_called()

    def test_altera(self) -> None:
        """Altera o evento e devolve o resultado."""
        self.servico.alterar.return_value = [
            {"mensagem": MENSAGEM_EVENTO_ALTERADO, "sucesso": True}
        ]

        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[_CODIGO_EVENTO]),
            CORPO,
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        identificador, dados = self.servico.alterar.call_args.args
        self.assertEqual(identificador, UUID(_CODIGO_EVENTO))
        self.assertEqual(dados["nome"], "Evento de teste")

    def test_altera_com_corpo_invalido_responde_400(self) -> None:
        """Corpo inválido é recusado antes do serviço."""
        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[_CODIGO_EVENTO]),
            {},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.servico.alterar.assert_not_called()

    def test_altera_inexistente_responde_404(self) -> None:
        """Evento que não existe responde 404."""
        self.servico.alterar.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[_CODIGO_EVENTO]),
            CORPO,
            format="json",
        )

        self.assertEqual(resposta.status_code, 404)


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
        autenticar_usuario(self.client)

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
        autenticar_usuario(self.client)

    @patch(_SERVICO)
    def test_cadastra_tipo(self, servico: MagicMock) -> None:
        """Devolve 201 com o tipo criado."""
        servico.return_value.inserir.return_value = _tipo_evento()

        resposta = self.client.post(_URL_LISTA, _cadastro(), format="json")

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["codigo_uuid"], _CODIGO_TIPO)
        servico.return_value.inserir.assert_called_once_with(
            dados=_DADOS_ESPERADOS,
            usuario=USUARIO_TESTE.auditoria,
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
        autenticar_usuario(self.client)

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
            usuario=USUARIO_TESTE.auditoria,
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
        autenticar_usuario(self.client)

    @patch(_SERVICO)
    def test_exclui_tipos(self, servico: MagicMock) -> None:
        """Devolve 204 sem corpo e repassa os UUIDs."""
        resposta = self.client.delete(
            _URL_EXCLUIR, {"codigos_uuid": [_CODIGO_TIPO]}, format="json"
        )

        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(resposta.content, b"")
        servico.return_value.excluir_por_codigos_uuid.assert_called_once_with(
            codigos_uuid=[UUID(_CODIGO_TIPO)],
            usuario=USUARIO_TESTE.auditoria,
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


_CODIGO_CALENDARIO = "00000000-0000-4000-8000-000000000011"


class TiposDoMesTest(ViewsEventoBase):
    """Confere a rota dos tipos de evento de cada dia do mês."""

    def test_repassa_o_filtro_e_devolve_os_dias(self) -> None:
        """Repassa mês, filtro, usuário e abrangência; devolve os dias.

        Sem o parâmetro, os eventos da SME entram.
        """
        self.servico.listar_tipos_do_mes.return_value = [
            {"dia": 2, "tipos_evento": ["Feriado"]}
        ]

        resposta = self.cliente.get(
            reverse("eventos-tipos-do-mes", args=[2]),
            {
                "tipo_calendario_uuid": _CODIGO_CALENDARIO,
                "dre_codigo": "100000",
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(), [{"dia": 2, "tipos_evento": ["Feriado"]}]
        )
        filtro, usuario, abrangencia = (
            self.servico.listar_tipos_do_mes.call_args.args
        )
        self.assertEqual(
            filtro,
            {
                "mes": 2,
                "tipo_calendario_uuid": UUID(_CODIGO_CALENDARIO),
                "evento_sme": True,
                "dre_codigo": "100000",
                "ue_codigo": None,
            },
        )
        self.assertEqual(usuario.rf, USUARIO_TESTE.auditoria.rf)
        self.assertEqual(abrangencia, ABRANGENCIA_SME)

    def test_recusa_mes_e_calendario_invalidos(self) -> None:
        """Mês fora de 1 a 12 e calendário ausente ou inválido dão 400."""
        valido = {"tipo_calendario_uuid": _CODIGO_CALENDARIO}
        casos: tuple[tuple[int, dict[str, str], str], ...] = (
            (13, valido, "mes"),
            (0, valido, "mes"),
            (2, {}, "tipo_calendario_uuid"),
            (2, {"tipo_calendario_uuid": "abc"}, "tipo_calendario_uuid"),
        )
        for mes, parametros, campo in casos:
            with self.subTest(mes=mes, parametros=parametros):
                resposta = self.cliente.get(
                    reverse("eventos-tipos-do-mes", args=[mes]), parametros
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertIn(campo, resposta.content.decode())
        self.servico.listar_tipos_do_mes.assert_not_called()


class EventosDoDiaTest(ViewsEventoBase):
    """Confere a rota dos eventos de um dia."""

    def test_repassa_o_filtro_e_devolve_os_eventos(self) -> None:
        """Repassa mês, dia e filtro; devolve os eventos com os nomes."""
        evento = {
            "codigo_uuid": UUID(_CODIGO_CALENDARIO),
            "nome": "Reunião de pais",
            "tipo_evento": "Reunião de Responsáveis",
            "dre_nome": "DA",
            "ue_tipo": 0,
            "ue_nome": "Todas",
            "descricao": None,
            "data_inicio": datetime(2026, 2, 10),
            "data_fim": datetime(2026, 2, 10),
        }
        self.servico.listar_eventos_do_dia.return_value = [evento]

        resposta = self.cliente.get(
            reverse("eventos-do-dia", args=[2, 10]),
            {
                "tipo_calendario_uuid": _CODIGO_CALENDARIO,
                "dre_codigo": "100000",
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [
                {
                    **evento,
                    "codigo_uuid": _CODIGO_CALENDARIO,
                    "data_inicio": "2026-02-10T00:00:00",
                    "data_fim": "2026-02-10T00:00:00",
                }
            ],
        )
        filtro, usuario, abrangencia = (
            self.servico.listar_eventos_do_dia.call_args.args
        )
        self.assertEqual(
            filtro,
            {
                "mes": 2,
                "dia": 10,
                "tipo_calendario_uuid": UUID(_CODIGO_CALENDARIO),
                "evento_sme": True,
                "dre_codigo": "100000",
                "ue_codigo": None,
            },
        )
        self.assertEqual(usuario.rf, USUARIO_TESTE.auditoria.rf)
        self.assertEqual(abrangencia, ABRANGENCIA_SME)

    def test_recusa_dia_e_calendario_invalidos(self) -> None:
        """Invalida dia fora de 1 a 31 e calendário ausente."""
        valido = {"tipo_calendario_uuid": _CODIGO_CALENDARIO}
        casos: tuple[tuple[int, dict[str, str], str], ...] = (
            (0, valido, "dia"),
            (32, valido, "dia"),
            (10, {}, "tipo_calendario_uuid"),
        )
        for dia, parametros, campo in casos:
            with self.subTest(dia=dia, parametros=parametros):
                resposta = self.cliente.get(
                    reverse("eventos-do-dia", args=[2, dia]), parametros
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertIn(campo, resposta.content.decode())
        self.servico.listar_eventos_do_dia.assert_not_called()
