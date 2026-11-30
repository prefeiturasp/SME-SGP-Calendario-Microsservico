"""Testes do model de tipo de feriado."""

from datetime import date
from typing import cast

from django.db import connection, models
from django.test import SimpleTestCase, TestCase

from apps.calendario.models import FeriadoCalendario
from apps.core.campos import DataSemHora, InteiroEmTexto
from apps.core.constants import TipoFeriado
from apps.core.models import ModeloBase


class FeriadoCalendarioMapeamentoTest(SimpleTestCase):
    """Valida o mapeamento para ``calendario.feriado_calendario``."""

    def test_herda_modelo_base_e_usa_tabela_do_banco(self) -> None:
        """Usa a auditoria comum e a tabela existente do legado."""
        self.assertTrue(issubclass(FeriadoCalendario, ModeloBase))
        self.assertEqual(
            FeriadoCalendario._meta.db_table, "feriado_calendario"
        )

    def test_id_e_chave_primaria_automatica(self) -> None:
        """Mapeia a identidade bigint como chave primária."""
        campo = FeriadoCalendario._meta.get_field("id")

        self.assertIsInstance(campo, models.BigAutoField)
        self.assertTrue(campo.primary_key)

    def test_mapeia_campos_obrigatorios(self) -> None:
        """Mapeia os campos de negócio como não nulos."""
        tipos: dict[str, type[models.Field[object, object]]] = {
            "nome": models.CharField,
            "abrangencia": models.IntegerField,
            "data_feriado": DataSemHora,
            "tipo": InteiroEmTexto,
            "ativo": models.BooleanField,
        }

        for nome, tipo in tipos.items():
            with self.subTest(nome=nome):
                campo = cast(
                    "models.Field[object, object]",
                    FeriadoCalendario._meta.get_field(nome),
                )
                self.assertIsInstance(campo, tipo)
                self.assertFalse(campo.null)

    def test_nome_tem_ate_cinquenta_caracteres(self) -> None:
        """Respeita o tamanho da coluna ``nome``."""
        campo = cast(
            "models.CharField[str, str]",
            FeriadoCalendario._meta.get_field("nome"),
        )
        self.assertEqual(campo.max_length, 50)

    def test_ativo_por_padrao(self) -> None:
        """Novo tipo de feriado nasce ativo, como no banco."""
        campo = FeriadoCalendario._meta.get_field("ativo")

        self.assertIs(campo.default, True)
        self.assertIs(campo.db_default, True)


class FeriadoCalendarioPersistenciaTest(TestCase):
    """Valida a gravação e a leitura dos campos convertidos."""

    def test_grava_tipo_como_texto_e_le_como_inteiro(self) -> None:
        """O tipo vai ao banco como texto e volta como inteiro."""
        feriado = FeriadoCalendario(
            nome="Natal",
            abrangencia=1,
            data_feriado=date(1900, 12, 25),
            tipo=TipoFeriado.FIXO,
        )
        feriado.marcar_criacao()
        feriado.save()

        with connection.cursor() as cursor:
            cursor.execute(
                "select tipo from feriado_calendario where id = %s",
                [feriado.pk],
            )
            (tipo_no_banco,) = cursor.fetchone()
        registro = FeriadoCalendario.objects.values(
            "tipo", "data_feriado", "ativo"
        ).get(pk=feriado.pk)

        self.assertEqual(tipo_no_banco, "1")
        self.assertEqual(registro["tipo"], TipoFeriado.FIXO)
        self.assertEqual(registro["data_feriado"], date(1900, 12, 25))
        self.assertTrue(registro["ativo"])
