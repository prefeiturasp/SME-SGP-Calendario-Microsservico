"""Testes dos códigos e mensagens de erro dos eventos."""

from django.test import SimpleTestCase

from apps.core.api.excecoes import STATUS_POR_CODIGO
from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
    MENSAGENS_ERRO_EVENTO,
    CodigoErroEvento,
)


class CodigosDeErroTest(SimpleTestCase):
    """Confere os códigos de erro dos eventos."""

    def test_todo_codigo_tem_mensagem(self) -> None:
        """Cada código tem uma mensagem."""
        sem_mensagem = set(CodigoErroEvento) - set(MENSAGENS_ERRO_EVENTO)

        self.assertEqual(sem_mensagem, set())

    def test_codigos_sao_o_proprio_nome(self) -> None:
        """O valor de cada código é igual ao nome do membro."""
        for codigo in CodigoErroEvento:
            with self.subTest(codigo=codigo):
                self.assertEqual(codigo.value, codigo.name)

    def test_status_http_dos_codigos_de_recurso_e_confirmacao(self) -> None:
        """O handler de erros conhece os códigos que mudam o status."""
        self.assertEqual(
            STATUS_POR_CODIGO[CodigoErroEvento.EVENTO_NAO_ENCONTRADO], 404
        )
        self.assertEqual(
            STATUS_POR_CODIGO[CodigoErroEvento.CONFIRMACAO_NECESSARIA], 602
        )
        for codigo in (
            CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO,
            CodigoErroEvento.FERIADO_NAO_ENCONTRADO,
        ):
            with self.subTest(codigo=codigo):
                self.assertEqual(STATUS_POR_CODIGO[codigo], 404)

    def test_tipo_nao_encontrado_igual_no_evento_e_no_tipo(self) -> None:
        """Evento e tipo de evento usam o mesmo código e a mesma mensagem."""
        codigo = CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO

        self.assertEqual(CODIGO_TIPO_EVENTO_NAO_ENCONTRADO, codigo.value)
        self.assertEqual(
            MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO, MENSAGENS_ERRO_EVENTO[codigo]
        )
        self.assertEqual(
            MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
            "O tipo de evento informado não existe.",
        )

    def test_demais_codigos_usam_o_status_padrao(self) -> None:
        """Os outros códigos de evento não têm status próprio (400)."""
        proprios = {
            CodigoErroEvento.EVENTO_NAO_ENCONTRADO,
            CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO,
            CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO,
            CodigoErroEvento.FERIADO_NAO_ENCONTRADO,
            CodigoErroEvento.CONFIRMACAO_NECESSARIA,
        }
        for codigo in set(CodigoErroEvento) - proprios:
            with self.subTest(codigo=codigo):
                self.assertNotIn(str(codigo), STATUS_POR_CODIGO)
