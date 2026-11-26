"""Testes das respostas de erro padronizadas do app core."""

from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.response import Response

from apps.core.responses_erros import erro


class TestErro(SimpleTestCase):
    """Valida a construção da resposta de erro padrão."""

    def test_deve_retornar_response_do_drf(self) -> None:
        """Retorna uma instância de Response do DRF."""
        resposta = erro("Falha")

        self.assertIsInstance(resposta, Response)

    def test_deve_usar_status_400_por_padrao(self) -> None:
        """Usa HTTP 400 quando nenhum status é informado."""
        resposta = erro("Dados inválidos")

        self.assertEqual(resposta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_deve_retornar_mensagem_no_corpo(self) -> None:
        """Coloca a mensagem na chave 'mensagem' do corpo."""
        resposta = erro("Dados inválidos")

        self.assertEqual(resposta.data, {"mensagem": "Dados inválidos"})

    def test_deve_aceitar_status_customizado(self) -> None:
        """Respeita o status HTTP informado pelo chamador."""
        resposta = erro("Não encontrado", status.HTTP_404_NOT_FOUND)

        self.assertEqual(resposta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resposta.data, {"mensagem": "Não encontrado"})

    def test_deve_aceitar_status_como_argumento_nomeado(self) -> None:
        """Aceita http_status por nome."""
        resposta = erro("Conflito", http_status=status.HTTP_409_CONFLICT)

        self.assertEqual(resposta.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resposta.data["mensagem"], "Conflito")
