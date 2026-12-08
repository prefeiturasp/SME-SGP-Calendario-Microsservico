"""Testes da tradução de exceções em respostas HTTP."""

from datetime import date
from types import SimpleNamespace

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase
from rest_framework.exceptions import NotAuthenticated, ValidationError

from apps.core.api.excecoes import tratar_excecao
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos.dominio.resultados import Violacao


class TratarErroDominioTest(SimpleTestCase):
    """Confere a resposta montada a partir do erro de domínio."""

    def test_codigo_desconhecido_vira_400(self) -> None:
        """Código sem status próprio responde 400 com o corpo padrão."""
        resposta = tratar_excecao(ErroDominio("QUALQUER", "Falhou."), {})

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data,
            {"codigo": "QUALQUER", "mensagem": "Falhou.", "erros": []},
        )

    def test_nao_encontrado_vira_404(self) -> None:
        """Códigos de recurso inexistente respondem 404."""
        for codigo in (
            "CALENDARIO_NAO_ENCONTRADO",
            "VISAO_NAO_GERADA",
            "EVENTO_NAO_ENCONTRADO",
        ):
            with self.subTest(codigo=codigo):
                resposta = tratar_excecao(ErroDominio(codigo, "x"), {})
                self.assertEqual(resposta.status_code, 404)

    def test_fora_da_abrangencia_vira_403(self) -> None:
        """O erro de abrangência responde com o status 403."""
        resposta = tratar_excecao(ErroDominio("PERMISSION_DENIED", "x"), {})
        assert resposta is not None
        self.assertEqual(resposta.status_code, 403)

    def test_confirmacao_necessaria_vira_602(self) -> None:
        """A confirmação de data responde com o status 602."""
        resposta = tratar_excecao(
            ErroDominio("CONFIRMACAO_NECESSARIA", "Confirme."), {}
        )

        self.assertEqual(resposta.status_code, 602)

    def test_violacao_vira_item_de_erros_com_datas_iso(self) -> None:
        """Violações do motor viram itens de erro com datas em ISO."""
        violacao = Violacao(
            "FERIADO_SEM_LIBERACAO", "Msg.", (date(2026, 9, 7),)
        )

        resposta = tratar_excecao(
            ErroDominio("VALIDACAO", "Inválido.", detalhes=[violacao]), {}
        )

        self.assertEqual(
            resposta.data["erros"],
            [
                {
                    "codigo": "FERIADO_SEM_LIBERACAO",
                    "mensagem": "Msg.",
                    "datas": ["2026-09-07"],
                }
            ],
        )

    def test_detalhe_que_nao_e_violacao_vira_mensagem(self) -> None:
        """Detalhe de outro tipo vira um erro genérico com o texto."""
        resposta = tratar_excecao(
            ErroDominio("VALIDACAO", "Inválido.", detalhes=["texto"]), {}
        )

        self.assertEqual(
            resposta.data["erros"],
            [{"codigo": "DETALHE", "mensagem": "texto"}],
        )


DETALHADO = {"view": SimpleNamespace(erros_detalhados=True)}


class TratarOutrasExcecoesTest(SimpleTestCase):
    """Confere as demais exceções tratadas."""

    def test_objeto_inexistente_vira_404(self) -> None:
        """Objeto inexistente responde 404 com código próprio."""
        resposta = tratar_excecao(ObjectDoesNotExist("sumiu"), DETALHADO)

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(resposta.data["codigo"], "NAO_ENCONTRADO")
        self.assertEqual(resposta.data["erros"], [])

    def test_validacao_por_campo(self) -> None:
        """Erro de campo do DRF vira um item de erro por mensagem."""
        resposta = tratar_excecao(
            ValidationError({"nome": ["Obrigatório."]}), DETALHADO
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.data["codigo"], "VALIDACAO")
        self.assertEqual(
            resposta.data["erros"],
            [
                {
                    "campo": "nome",
                    "codigo": "invalid",
                    "mensagem": "Obrigatório.",
                }
            ],
        )

    def test_validacao_sem_campo(self) -> None:
        """Erro em lista não tem campo."""
        resposta = tratar_excecao(ValidationError(["Inválido."]), DETALHADO)

        self.assertEqual(
            resposta.data["erros"],
            [{"campo": None, "codigo": "invalid", "mensagem": "Inválido."}],
        )

    def test_excecao_do_drf_segue_o_padrao(self) -> None:
        """Exceções do DRF mantêm a resposta padrão do framework."""
        resposta = tratar_excecao(NotAuthenticated(), {})

        self.assertEqual(resposta.status_code, 401)

    def test_excecao_desconhecida_sobe_como_500(self) -> None:
        """Sem tratamento, devolve nada para o Django responder 500."""
        self.assertIsNone(tratar_excecao(RuntimeError("falha"), {}))

    def test_view_sem_o_pedido_mantem_o_formato_padrao(self) -> None:
        """Sem ``erros_detalhados``, o corpo segue o formato padrão."""
        resposta = tratar_excecao(
            ValidationError({"nome": ["Obrigatório."]}), {}
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("mensagens", resposta.data)
        self.assertNotIn("erros", resposta.data)
