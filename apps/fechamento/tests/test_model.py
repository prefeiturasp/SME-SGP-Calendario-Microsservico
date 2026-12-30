"""Testes do mapeamento dos models de reabertura."""

from typing import Any, cast

from django.db import models
from django.test import SimpleTestCase

from apps.calendario.models import (
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
)
from apps.core.models import ModeloBase
from apps.fechamento.models import (
    FechamentoReabertura,
    FechamentoReaberturaBimestre,
)


class MapeamentoTest(SimpleTestCase):
    """Confere tabelas, colunas e relacionamentos."""

    def test_tabelas_existentes_nao_sao_gerenciadas(self) -> None:
        """As tabelas já existem no banco e não são criadas pelo MS."""
        self.assertFalse(FechamentoReabertura._meta.managed)
        self.assertFalse(FechamentoReaberturaBimestre._meta.managed)
        self.assertEqual(
            FechamentoReabertura._meta.db_table, "fechamento_reabertura"
        )
        self.assertEqual(
            FechamentoReaberturaBimestre._meta.db_table,
            "fechamento_reabertura_bimestre",
        )

    def test_colunas_das_chaves(self) -> None:
        """As chaves usam as colunas da tabela existente."""
        for nome, coluna in (("tipo_calendario", "tipo_calendario_id"),):
            with self.subTest(campo=nome):
                campo = FechamentoReabertura._meta.get_field(nome)
                self.assertEqual(getattr(campo, "column", None), coluna)
        for nome in ("dre_id", "ue_id"):
            with self.subTest(campo=nome):
                campo_codigo = cast(
                    Any, FechamentoReabertura._meta.get_field(nome)
                )
                self.assertIsInstance(campo_codigo, models.CharField)
                self.assertEqual(campo_codigo.column, nome)
                self.assertEqual(campo_codigo.max_length, 15)
                self.assertTrue(campo_codigo.null)
        campo = FechamentoReaberturaBimestre._meta.get_field("reabertura")
        self.assertEqual(
            getattr(campo, "column", None), "fechamento_reabertura_id"
        )

    def test_campos_anulaveis_como_no_banco(self) -> None:
        """Situação e período podem estar nulos nos registros carregados."""
        for nome in ("status", "inicio", "fim"):
            with self.subTest(campo=nome):
                campo = FechamentoReabertura._meta.get_field(nome)
                self.assertTrue(getattr(campo, "null", False))

    def test_auditoria_obrigatoria_como_no_modelo_base(self) -> None:
        """As duas tabelas herdam as colunas obrigatórias da base."""
        for modelo in (FechamentoReabertura, FechamentoReaberturaBimestre):
            self.assertTrue(issubclass(modelo, ModeloBase))
            for nome in ("excluido", "criado_em", "codigo_uuid"):
                with self.subTest(modelo=modelo.__name__, campo=nome):
                    campo = modelo._meta.get_field(nome)
                    self.assertFalse(getattr(campo, "null", True))

    def test_bimestres_pela_reabertura(self) -> None:
        """Os bimestres são acessados por ``reabertura.bimestres``."""
        self.assertIs(
            FechamentoReabertura._meta.get_field("bimestres").related_model,
            FechamentoReaberturaBimestre,
        )


class PeriodoFechamentoBimestreModelTest(SimpleTestCase):
    """Protege as obrigatoriedades equivalentes ao legado."""

    def test_vinculos_e_datas_sao_obrigatorios(self) -> None:
        """Não permite fechamento sem pai, período ou datas."""
        for nome in (
            "periodo_fechamento",
            "periodo_escolar",
            "inicio_fechamento",
            "final_fechamento",
        ):
            with self.subTest(nome=nome):
                campo = cast(
                    Any, PeriodoFechamentoBimestre._meta.get_field(nome)
                )
                self.assertFalse(campo.null)
        self.assertIsInstance(
            PeriodoFechamentoBimestre._meta.get_field("periodo_fechamento"),
            models.ForeignKey,
        )

    def test_possui_campos_de_auditoria(self) -> None:
        """Registra autor e momento de criação e alteração."""
        for modelo in (PeriodoFechamento, PeriodoFechamentoBimestre):
            self.assertTrue(issubclass(modelo, ModeloBase))
            for nome in (
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
                "codigo_uuid",
                "excluido",
            ):
                with self.subTest(modelo=modelo.__name__, nome=nome):
                    self.assertIsNotNone(modelo._meta.get_field(nome))
