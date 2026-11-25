"""Testes das views do app eventos."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.excecoes import ErroDominio
from apps.eventos.constants import (
    MENSAGEM_EVENTO_ALTERADO,
    MENSAGEM_EVENTO_CADASTRADO,
    MENSAGEM_EVENTOS_EXCLUIDOS,
)
from apps.eventos.erros import CodigoErroEvento
from apps.motor_dias_letivos.dominio.resultados import Violacao

SERVICO = "apps.eventos.api.views.ServicoEvento"
USUARIO = {"HTTP_X_USUARIO_RF": "0000001", "HTTP_X_USUARIO_NOME": "Fulano"}
CORPO = {
    "tipo_calendario_id": 1,
    "tipo_evento_id": 2,
    "nome": "Evento de teste",
    "data_inicio": "2026-03-10",
}


@override_settings(API_KEY="chave-de-teste", API_KEY_HEADER="X-API-Key")
class ViewsEventoBase(SimpleTestCase):
    """Prepara o cliente autenticado e o serviço substituído."""

    def setUp(self) -> None:
        """Cria o cliente com API Key e substitui o serviço."""
        self.cliente = APIClient()
        self.cliente.credentials(HTTP_X_API_KEY="chave-de-teste")
        patcher = patch(SERVICO)
        self.addCleanup(patcher.stop)
        self.servico: MagicMock = patcher.start().return_value


class AutenticacaoTest(ViewsEventoBase):
    """Confere a exigência de API Key."""

    def test_sem_api_key_responde_401(self) -> None:
        """Nenhuma rota de eventos é pública."""
        cliente = APIClient()

        self.assertEqual(
            cliente.get(reverse("eventos-lista")).status_code, 401
        )
        self.assertEqual(
            cliente.get(reverse("eventos-detalhe", args=[1])).status_code,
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
            "pagina_atual": 0,
        }

        resposta = self.cliente.get(
            reverse("eventos-lista"),
            {"tipo_calendario_id": 1, "data_inicio": "2026-03-01"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["total_itens"], 0)
        filtro = self.servico.listar.call_args.args[0]
        self.assertEqual(filtro["tipo_calendario_id"], 1)
        self.assertEqual(filtro["data_inicio"], date(2026, 3, 1))

    def test_filtro_invalido_responde_400(self) -> None:
        """Sem o calendário, o erro vem no formato padrão."""
        resposta = self.cliente.get(reverse("eventos-lista"))

        self.assertEqual(resposta.status_code, 400)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo"], "VALIDACAO")
        self.assertEqual(corpo["erros"][0]["campo"], "tipo_calendario_id")
        self.servico.listar.assert_not_called()


class CriarTest(ViewsEventoBase):
    """Confere o cadastro."""

    def test_cria_e_responde_200(self) -> None:
        """Cadastra com o usuário dos headers e devolve o resultado."""
        self.servico.criar.return_value = [
            {"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}
        ]

        resposta = self.cliente.post(
            reverse("eventos-lista"), CORPO, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [{"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}],
        )
        dados, usuario = self.servico.criar.call_args.args
        self.assertEqual(dados["data_inicio"], date(2026, 3, 10))
        self.assertEqual(usuario.rf, "0000001")
        self.assertEqual(usuario.nome, "Fulano")

    def test_sem_usuario_responde_400(self) -> None:
        """Escrita sem usuário é recusada."""
        resposta = self.cliente.post(
            reverse("eventos-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["codigo"], "USUARIO_NAO_INFORMADO")
        self.servico.criar.assert_not_called()

    def test_corpo_invalido_responde_400(self) -> None:
        """Corpo incompleto lista os campos com erro."""
        resposta = self.cliente.post(
            reverse("eventos-lista"), {}, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 400)
        campos = {erro["campo"] for erro in resposta.json()["erros"]}
        self.assertEqual(
            campos,
            {"tipo_calendario_id", "tipo_evento_id", "nome", "data_inicio"},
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
            reverse("eventos-lista"), CORPO, format="json", **USUARIO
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
            reverse("eventos-lista"), CORPO, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 602)
        self.assertEqual(
            resposta.json()["codigo"], CodigoErroEvento.CONFIRMACAO_NECESSARIA
        )


class ExcluirTest(ViewsEventoBase):
    """Confere a exclusão em lote."""

    def test_aceita_objeto_com_ids(self) -> None:
        """O corpo no formato de objeto exclui os eventos."""
        self.servico.excluir.return_value = 2

        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"ids": [1, 2]}, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [{"mensagem": MENSAGEM_EVENTOS_EXCLUIDOS, "sucesso": True}],
        )
        self.assertEqual(self.servico.excluir.call_args.args[0], [1, 2])

    def test_aceita_lista_pura(self) -> None:
        """O corpo como lista de identificadores também vale."""
        self.cliente.delete(
            reverse("eventos-lista"), [3, 4], format="json", **USUARIO
        )

        self.assertEqual(self.servico.excluir.call_args.args[0], [3, 4])

    def test_lista_vazia_responde_400(self) -> None:
        """Sem identificadores, a exclusão é recusada."""
        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"ids": []}, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 400)
        self.servico.excluir.assert_not_called()

    def test_sem_usuario_responde_400(self) -> None:
        """Exclusão sem usuário é recusada."""
        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"ids": [1]}, format="json"
        )

        self.assertEqual(resposta.status_code, 400)

    def test_evento_inexistente_responde_404(self) -> None:
        """Nenhum evento encontrado responde 404."""
        self.servico.excluir.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.delete(
            reverse("eventos-lista"), {"ids": [9]}, format="json", **USUARIO
        )

        self.assertEqual(resposta.status_code, 404)


class DetalheTest(ViewsEventoBase):
    """Confere a consulta e a alteração de um evento."""

    def test_consulta(self) -> None:
        """Devolve o detalhe do evento."""
        self.servico.obter.return_value = {
            "id": 5,
            "nome": "Evento",
            "descricao": None,
            "data_inicio": date(2026, 3, 10),
            "data_fim": date(2026, 3, 10),
            "letivo": "2",
            "feriado_id": None,
            "tipo_calendario_id": 1,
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

        resposta = self.cliente.get(reverse("eventos-detalhe", args=[5]))

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["id"], 5)
        self.servico.obter.assert_called_once_with(5)

    def test_consulta_inexistente_responde_404(self) -> None:
        """Evento que não existe responde 404 no formato padrão."""
        self.servico.obter.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.get(reverse("eventos-detalhe", args=[5]))

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json()["codigo"], CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )

    def test_altera(self) -> None:
        """Altera o evento com o usuário dos headers."""
        self.servico.alterar.return_value = [
            {"mensagem": MENSAGEM_EVENTO_ALTERADO, "sucesso": True}
        ]

        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[5]),
            CORPO,
            format="json",
            **USUARIO,
        )

        self.assertEqual(resposta.status_code, 200)
        identificador, dados, usuario = self.servico.alterar.call_args.args
        self.assertEqual(identificador, 5)
        self.assertEqual(dados["nome"], "Evento de teste")
        self.assertEqual(usuario.rf, "0000001")

    def test_altera_sem_usuario_responde_400(self) -> None:
        """Alteração sem usuário é recusada."""
        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[5]), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 400)

    def test_altera_com_corpo_invalido_responde_400(self) -> None:
        """Corpo inválido é recusado antes do serviço."""
        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[5]),
            {},
            format="json",
            **USUARIO,
        )

        self.assertEqual(resposta.status_code, 400)
        self.servico.alterar.assert_not_called()

    def test_altera_inexistente_responde_404(self) -> None:
        """Evento que não existe responde 404."""
        self.servico.alterar.side_effect = ErroDominio(
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO, "Evento não encontrado."
        )

        resposta = self.cliente.put(
            reverse("eventos-detalhe", args=[5]),
            CORPO,
            format="json",
            **USUARIO,
        )

        self.assertEqual(resposta.status_code, 404)
