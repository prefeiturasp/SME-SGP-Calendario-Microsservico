"""Testes dos models do app eventos."""

from typing import cast

from django.db import models
from django.test import SimpleTestCase

from apps.calendario.models import TipoCalendario
from apps.core.models import ModeloBase
from apps.eventos.models import Evento, EventoTipo


class TestEvento(SimpleTestCase):
    """Valida o mapeamento da tabela externa de eventos."""

    def test_herda_campos_de_auditoria_do_modelo_base(self) -> None:
        """Reutiliza o contrato comum de auditoria e exclusão lógica."""
        self.assertTrue(issubclass(Evento, ModeloBase))

    def test_mapeia_tabela_gerenciada_por_migrations(self) -> None:
        """Administra a tabela existente por migrations do projeto."""
        self.assertEqual(Evento._meta.db_table, "evento")
        self.assertTrue(Evento._meta.managed)

    def test_mapeia_tipo_calendario_como_chave_estrangeira(self) -> None:
        """Usa a coluna tipo_calendario_id para consultar vínculos."""
        campo = Evento._meta.get_field("tipo_calendario")

        self.assertIsInstance(campo, models.ForeignKey)
        self.assertEqual(campo.remote_field.model, TipoCalendario)
        self.assertEqual(campo.column, "tipo_calendario_id")

    def test_mapeia_exclusao_logica_sem_filtrar_repository(self) -> None:
        """Representa o indicador de exclusão existente no evento."""
        campo = Evento._meta.get_field("excluido")

        self.assertIsInstance(campo, models.BooleanField)
        self.assertIs(campo.default, False)

    def test_herda_codigo_uuid_do_modelo_base(self) -> None:
        """Usa o UUID obrigatório e autogerado do modelo base."""
        campo = Evento._meta.get_field("codigo_uuid")

        self.assertIsInstance(campo, models.UUIDField)
        self.assertFalse(campo.null)
        self.assertTrue(campo.unique)
        self.assertTrue(callable(campo.default))

    def test_mapeia_textos_opcionais_como_nulos(self) -> None:
        """Descrição, DRE e UE ausentes ficam nulos, como na tabela."""
        for nome in ("descricao", "dre_id", "ue_id"):
            with self.subTest(nome=nome):
                campo = cast(
                    "models.Field[object, object]",
                    Evento._meta.get_field(nome),
                )
                self.assertIsInstance(campo, models.CharField)
                self.assertTrue(campo.null)
                self.assertTrue(campo.blank)

    def test_mapeia_tipo_evento_como_chave_estrangeira(self) -> None:
        """Usa a coluna tipo_evento_id da tabela existente."""
        campo = Evento._meta.get_field("tipo_evento")

        self.assertIsInstance(campo, models.ForeignKey)
        self.assertEqual(campo.remote_field.model, EventoTipo)
        self.assertEqual(campo.column, "tipo_evento_id")


class TestEventoTipo(SimpleTestCase):
    """Valida o mapeamento da tabela externa de tipos de evento."""

    def test_herda_campos_de_auditoria_do_modelo_base(self) -> None:
        """Reutiliza o contrato comum de auditoria e exclusão lógica."""
        self.assertTrue(issubclass(EventoTipo, ModeloBase))

    def test_mapeia_tabela_gerenciada_por_migrations(self) -> None:
        """Administra evento_tipo por migrations do projeto."""
        self.assertEqual(EventoTipo._meta.db_table, "evento_tipo")
        self.assertTrue(EventoTipo._meta.managed)

    def test_herda_codigo_uuid_obrigatorio_e_gerado(self) -> None:
        """Usa o UUID obrigatório e autogerado do modelo base."""
        campo = EventoTipo._meta.get_field("codigo_uuid")

        self.assertIsInstance(campo, models.UUIDField)
        self.assertFalse(campo.null)
        self.assertTrue(campo.unique)
        self.assertTrue(callable(campo.default))
