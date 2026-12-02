"""Testes do repository da outbox transacional."""

from datetime import timedelta
from typing import cast
from uuid import UUID

from django.test import TestCase
from django.utils import timezone

from apps.core.models import AcaoOutbox, Outbox, SituacaoOutbox
from apps.core.repository import RepositorioOutbox

CODIGO_UUID = UUID("12345678-1234-5678-1234-567812345678")


def _transaction_id(mensagem: dict[str, object]) -> UUID:
    """Obtém o identificador tipado de uma mensagem retornada."""
    return cast(UUID, mensagem["transaction_id"])


class TestRepositorioOutbox(TestCase):
    """Valida a persistência e as transições da outbox."""

    def setUp(self) -> None:
        """Prepara o repository para cada teste."""
        self.repositorio = RepositorioOutbox()

    def _inserir(
        self,
        registro_id: int,
        sequencia: int,
        **campos: object,
    ) -> dict[str, object]:
        """Insere uma mensagem pendente com os dados comuns dos testes."""
        dados: dict[str, object] = {
            "tabela": "evento",
            "registro_id": registro_id,
            "codigo_uuid": CODIGO_UUID,
            "acao": AcaoOutbox.INSERIR,
            "sequencia": sequencia,
            "payload": {"id": registro_id},
        }
        dados.update(campos)
        return self.repositorio.inserir(dados)

    def test_insere_mensagem_pendente(self) -> None:
        """Persiste a mensagem e devolve seus defaults."""
        mensagem = self._inserir(10, 1)

        self.assertIsInstance(mensagem["transaction_id"], UUID)
        self.assertEqual(mensagem["situacao"], SituacaoOutbox.PENDENTE)
        self.assertEqual(mensagem["tentativas"], 0)
        self.assertEqual(mensagem["versao_payload"], 1)
        self.assertEqual(mensagem["payload"], {"id": 10})

    def test_lista_somente_pendencias_liberadas_em_ordem(self) -> None:
        """Ignora retry futuro e mensagens já publicadas."""
        referencia = timezone.now()
        primeira = self._inserir(10, 1)
        segunda = self._inserir(
            20,
            1,
            proxima_tentativa_em=referencia - timedelta(minutes=1),
        )
        futura = self._inserir(
            30,
            1,
            proxima_tentativa_em=referencia + timedelta(minutes=1),
        )
        publicada = self._inserir(40, 1)
        self.repositorio.marcar_publicada(
            _transaction_id(publicada), referencia
        )

        pendentes = self.repositorio.listar_pendentes(10, referencia)

        self.assertEqual(
            [mensagem["transaction_id"] for mensagem in pendentes],
            [primeira["transaction_id"], segunda["transaction_id"]],
        )
        self.assertNotIn(
            futura["transaction_id"],
            [mensagem["transaction_id"] for mensagem in pendentes],
        )

    def test_respeita_limite_da_listagem(self) -> None:
        """Retorna no máximo a quantidade solicitada."""
        self._inserir(10, 1)
        self._inserir(20, 1)

        self.assertEqual(len(self.repositorio.listar_pendentes(1)), 1)

    def test_recusa_limite_negativo(self) -> None:
        """Não aceita uma quantidade negativa de pendências."""
        with self.assertRaisesRegex(ValueError, "limite"):
            self.repositorio.listar_pendentes(-1)

    def test_marca_mensagem_como_publicada(self) -> None:
        """Registra sucesso e remove dados de retry e erro."""
        proxima = timezone.now() + timedelta(minutes=5)
        mensagem = self._inserir(
            10,
            1,
            tentativas=2,
            proxima_tentativa_em=proxima,
            ultimo_erro="Indisponível",
        )
        publicado_em = timezone.now()

        atualizada = self.repositorio.marcar_publicada(
            _transaction_id(mensagem), publicado_em
        )

        self.assertEqual(atualizada["situacao"], SituacaoOutbox.PUBLICADA)
        self.assertEqual(atualizada["publicado_em"], publicado_em)
        self.assertIsNone(atualizada["proxima_tentativa_em"])
        self.assertIsNone(atualizada["ultimo_erro"])
        self.assertEqual(atualizada["tentativas"], 2)

    def test_registra_falha_e_incrementa_tentativas(self) -> None:
        """Mantém a mensagem pendente e incrementa a tentativa no banco."""
        mensagem = self._inserir(10, 1, tentativas=2)
        proxima = timezone.now() + timedelta(minutes=5)

        atualizada = self.repositorio.registrar_falha(
            _transaction_id(mensagem), "Broker indisponível", proxima
        )

        self.assertEqual(atualizada["situacao"], SituacaoOutbox.PENDENTE)
        self.assertEqual(atualizada["tentativas"], 3)
        self.assertEqual(atualizada["ultimo_erro"], "Broker indisponível")
        self.assertEqual(atualizada["proxima_tentativa_em"], proxima)
        self.assertIsNone(atualizada["publicado_em"])

    def test_recusa_transicao_de_mensagem_que_nao_esta_pendente(self) -> None:
        """Não altera uma mensagem ausente ou já publicada."""
        mensagem = self._inserir(10, 1)
        transaction_id = _transaction_id(mensagem)
        self.repositorio.marcar_publicada(transaction_id)

        with self.assertRaises(Outbox.DoesNotExist):
            self.repositorio.registrar_falha(
                transaction_id,
                "Falha tardia",
                timezone.now(),
            )
