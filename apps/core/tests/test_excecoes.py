"""Testes do erro de domínio."""

from django.http import Http404
from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.api.excecoes import montar_corpo_erro, tratar_excecao
from apps.core.excecoes import ErroDominio, NegocioError


class ErroDominioTest(SimpleTestCase):
    """Confere os dados pelo erro de domínio."""

    def test_guarda_codigo_e_mensagem(self) -> None:
        """Guarda o código e usa a mensagem como texto do erro."""
        erro = ErroDominio(
            "CALENDARIO_NAO_ENCONTRADO", "Tipo de calendário não encontrado."
        )
        self.assertEqual(erro.codigo, "CALENDARIO_NAO_ENCONTRADO")
        self.assertEqual(erro.mensagem, "Tipo de calendário não encontrado.")
        self.assertEqual(str(erro), "Tipo de calendário não encontrado.")

    def test_sem_detalhes_usa_lista_vazia(self) -> None:
        """Usa lista vazia quando não há detalhes."""
        erro = ErroDominio("VISAO_NAO_GERADA", "x")
        self.assertEqual(erro.detalhes, [])

    def test_guarda_os_detalhes(self) -> None:
        """Leva os detalhes que causaram o erro, em lista."""
        erro = ErroDominio("BIMESTRES_INVALIDOS", "x", detalhes=("a", "b"))
        self.assertEqual(erro.detalhes, ["a", "b"])

    def test_pode_ser_capturado_pelo_tipo(self) -> None:
        """Pode ser capturado como ErroDominio."""
        with self.assertRaises(ErroDominio):
            raise ErroDominio("CALENDARIO_SEM_BIMESTRES", "x")


class NegocioErrorTest(SimpleTestCase):
    """Testes da ``NegocioError``."""

    def test_status_padrao_e_400(self) -> None:
        """Sem status informado, o erro usa 400."""
        erro = NegocioError("Mensagem.", "CODIGO")

        self.assertEqual(erro.mensagem, "Mensagem.")
        self.assertEqual(erro.codigo, "CODIGO")
        self.assertEqual(erro.status_code, 400)
        self.assertEqual(str(erro), "Mensagem.")

    def test_aceita_status_404(self) -> None:
        """O status informado é guardado no erro."""
        erro = NegocioError("Mensagem.", "CODIGO", 404)

        self.assertEqual(erro.status_code, 404)

    def test_aceita_lista_de_mensagens(self) -> None:
        """A lista de mensagens é guardada como recebida."""
        erro = NegocioError(["Primeira.", "Segunda."], "CODIGO")

        self.assertEqual(erro.mensagem, ["Primeira.", "Segunda."])


class MontarCorpoErroTest(SimpleTestCase):
    """Testes da ``montar_corpo_erro``."""

    def test_converte_mensagem_unica_em_lista(self) -> None:
        """Uma mensagem em texto vira uma lista com um item."""
        self.assertEqual(
            montar_corpo_erro("CODIGO", "Mensagem."),
            {"codigo": "CODIGO", "mensagens": ["Mensagem."]},
        )

    def test_mantem_lista_de_mensagens(self) -> None:
        """Uma lista de mensagens é mantida na mesma ordem."""
        self.assertEqual(
            montar_corpo_erro("CODIGO", ["Primeira.", "Segunda."]),
            {"codigo": "CODIGO", "mensagens": ["Primeira.", "Segunda."]},
        )


class TratarExcecaoTest(SimpleTestCase):
    """Testes da ``tratar_excecao``."""

    def test_negocio_error_usa_codigo_mensagem_e_status(self) -> None:
        """A ``NegocioError`` vira o corpo padronizado com o seu status."""
        resposta = tratar_excecao(
            NegocioError("Não encontrado.", "NAO_ENCONTRADO", 404), {}
        )

        assert resposta is not None
        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.data,
            {"codigo": "NAO_ENCONTRADO", "mensagens": ["Não encontrado."]},
        )

    def test_negocio_error_com_lista_devolve_todas_as_mensagens(
        self,
    ) -> None:
        """Uma ``NegocioError`` com lista devolve todas as mensagens."""
        resposta = tratar_excecao(
            NegocioError(["Primeira.", "Segunda."], "INVALIDO"), {}
        )

        assert resposta is not None
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data,
            {"codigo": "INVALIDO", "mensagens": ["Primeira.", "Segunda."]},
        )

    def test_excecao_do_drf_usa_codigo_padrao(self) -> None:
        """Exceções do DRF usam o ``default_code`` em maiúsculas."""
        resposta = tratar_excecao(NotFound("Registro ausente."), {})

        assert resposta is not None
        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.data,
            {"codigo": "NOT_FOUND", "mensagens": ["Registro ausente."]},
        )

    def test_validation_error_achata_as_mensagens(self) -> None:
        """Os erros por campo viram uma lista única de mensagens."""
        erro = ValidationError(
            {"campo": ["Erro 1."], "outro": ["Erro 2.", "Erro 3."]}
        )

        resposta = tratar_excecao(erro, {})

        assert resposta is not None
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data,
            {
                "codigo": "INVALID",
                "mensagens": ["Erro 1.", "Erro 2.", "Erro 3."],
            },
        )

    def test_excecao_do_django_usa_nome_do_status(self) -> None:
        """Sem ``default_code``, o código vem do nome do status HTTP."""
        resposta = tratar_excecao(Http404(), {})

        assert resposta is not None
        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(resposta.data["codigo"], "NOT_FOUND")
        self.assertTrue(resposta.data["mensagens"])

    def test_excecao_generica_nao_e_tratada(self) -> None:
        """Erros não tratados devolvem None para o Django responder 500."""
        self.assertIsNone(tratar_excecao(RuntimeError("falha"), {}))
