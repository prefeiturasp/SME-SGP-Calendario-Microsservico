"""Testes dos resultados do motor de dias letivos."""

from django.test import SimpleTestCase

from apps.motor_dias_letivos.dominio.resultados import Violacao


class ViolacaoTest(SimpleTestCase):
    """Confere os valores padrão da violação."""

    def test_violacao_sem_datas_tem_tupla_vazia(self) -> None:
        """Usa tupla vazia quando a violação não tem datas."""
        violacao = Violacao(codigo="NUMERO_REPETIDO", mensagem="x")
        self.assertEqual(violacao.datas, ())
