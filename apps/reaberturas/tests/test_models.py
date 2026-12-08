"""Testes do mapeamento dos models de reabertura."""

from django.test import SimpleTestCase

from apps.reaberturas.models import FechamentoReabertura, FechamentoReaberturaBimestre


class MapeamentoTest(SimpleTestCase):
    """Confere tabelas, colunas e relacionamentos."""

    def test_tabelas_existentes_nao_sao_gerenciadas(self) -> None:
        """As tabelas já existem no banco e não são criadas pelo MS."""
        self.assertFalse(FechamentoReabertura._meta.managed)
        self.assertFalse(FechamentoReaberturaBimestre._meta.managed)
        self.assertEqual(FechamentoReabertura._meta.db_table, "fechamento_reabertura")
        self.assertEqual(
            FechamentoReaberturaBimestre._meta.db_table,
            "fechamento_reabertura_bimestre",
        )

    def test_colunas_das_chaves(self) -> None:
        """As chaves usam as colunas da tabela existente."""
        for nome, coluna in (
            ("tipo_calendario", "tipo_calendario_id"),
            ("dre", "dre_id"),
            ("ue", "ue_id"),
        ):
            with self.subTest(campo=nome):
                campo = FechamentoReabertura._meta.get_field(nome)
                self.assertEqual(getattr(campo, "column", None), coluna)
        campo = FechamentoReaberturaBimestre._meta.get_field("reabertura")
        self.assertEqual(
            getattr(campo, "column", None), "fechamento_reabertura_id"
        )

    def test_campos_anulaveis_como_no_banco(self) -> None:
        """Exclusão e criação podem estar nulas nos registros carregados."""
        for nome in ("excluido", "criado_em", "status", "inicio", "fim"):
            with self.subTest(campo=nome):
                campo = FechamentoReabertura._meta.get_field(nome)
                self.assertTrue(getattr(campo, "null" \
                "", False))
        codigo = FechamentoReabertura._meta.get_field("codigo_uuid")
        self.assertFalse(getattr(codigo, "null", True))

    def test_bimestres_pela_reabertura(self) -> None:
        """Os bimestres são acessados por ``reabertura.bimestres``."""
        self.assertIs(
            FechamentoReabertura._meta.get_field("bimestres").related_model,
            FechamentoReaberturaBimestre,
        )
