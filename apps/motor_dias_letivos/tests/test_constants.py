"""Testes dos códigos do motor de dias letivos."""

from django.test import SimpleTestCase

from apps.motor_dias_letivos.constants import (
    MENSAGENS_ERRO,
    MENSAGENS_VIOLACAO,
    Aviso,
    CodigoErro,
    CodigoViolacao,
    Motivo,
)


class ConstantesMotorTest(SimpleTestCase):
    """Confere os códigos gravados na visão e devolvidos aos CRUDs."""

    def test_motivos_aceitos_pelo_banco(self) -> None:
        """Usa os mesmos motivos do CHECK de visao_calendario_dia."""
        self.assertEqual(
            {str(motivo) for motivo in Motivo},
            {
                "DIA_UTIL",
                "FIM_DE_SEMANA",
                "FERIADO",
                "EVENTO_SME",
                "EVENTO_UE",
                "FORA_DE_BIMESTRE",
                "LIBERACAO_EXCEPCIONAL",
            },
        )

    def test_avisos_cabem_na_coluna(self) -> None:
        """Cabem nos 30 caracteres das colunas motivo e aviso."""
        for codigo in [*Motivo, *Aviso]:
            self.assertLessEqual(len(codigo), 30, codigo)

    def test_toda_violacao_tem_mensagem(self) -> None:
        """Tem uma mensagem para cada código de violação."""
        self.assertEqual(set(MENSAGENS_VIOLACAO), set(CodigoViolacao))

    def test_todo_erro_tem_mensagem(self) -> None:
        """Tem uma mensagem para cada código de erro."""
        self.assertEqual(set(MENSAGENS_ERRO), set(CodigoErro))
