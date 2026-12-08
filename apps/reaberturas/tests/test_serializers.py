"""Testes dos serializers do app reaberturas."""

from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from apps.reaberturas.constants import Abrangencia
from apps.reaberturas.serializers import (
    FiltroListagemSerializer,
    ReaberturaDetalheSerializer,
)

CALENDARIO = "00000000-0000-0000-0000-000000000001"


class FiltroListagemTest(SimpleTestCase):
    """Confere os parâmetros da listagem."""

    def test_calendario_obrigatorio(self) -> None:
        """Sem calendário, a busca é recusada."""
        filtro = FiltroListagemSerializer(data={})

        self.assertFalse(filtro.is_valid())
        self.assertIn("tipo_calendario_uuid", filtro.errors)

    def test_calendario_precisa_ser_uuid(self) -> None:
        """O id inteiro do calendário não é aceito."""
        filtro = FiltroListagemSerializer(data={"tipo_calendario_uuid": "7"})

        self.assertFalse(filtro.is_valid())

    def test_paginacao_padrao(self) -> None:
        """Sem paginação, vale a página 1 com 10 itens."""
        filtro = FiltroListagemSerializer(
            data={"tipo_calendario_uuid": CALENDARIO, "dre_codigo": ""}
        )

        self.assertTrue(filtro.is_valid(), filtro.errors)
        self.assertEqual(filtro.validated_data["pagina_atual"], 1)
        self.assertEqual(filtro.validated_data["tamanho_pagina"], 10)
        self.assertEqual(filtro.validated_data["dre_codigo"], "")

    def test_limites_da_paginacao(self) -> None:
        """Página começa em 1 e o tamanho vai até 100."""
        for campo, valor in (
            ("pagina_atual", 0),
            ("tamanho_pagina", 0),
            ("tamanho_pagina", 101),
        ):
            with self.subTest(campo=campo, valor=valor):
                filtro = FiltroListagemSerializer(
                    data={"tipo_calendario_uuid": CALENDARIO, campo: valor}
                )

                self.assertFalse(filtro.is_valid())
                self.assertIn(campo, filtro.errors)


class DetalheTest(SimpleTestCase):
    """Confere o formato do detalhe."""

    def test_datas_e_campos_publicos(self) -> None:
        """Datas saem em AAAA-MM-DD e ids internos não aparecem."""
        dados = ReaberturaDetalheSerializer(
            {
                "id": 10,
                "codigo_uuid": UUID("00000000-0000-0000-0000-000000000002"),
                "descricao": "Reabertura de teste",
                "data_inicio": date(2026, 7, 4),
                "data_fim": date(2026, 9, 14),
                "bimestres": [1, 2],
                "quantidade_bimestres_calendario": 4,
                "tipo_calendario_uuid": UUID(CALENDARIO),
                "ano_letivo": 2026,
                "modalidade_id": 1,
                "dre_codigo": None,
                "ue_codigo": None,
                "abrangencia": Abrangencia.REDE,
                "criado_em": datetime(
                    2026, 6, 1, 10, tzinfo=ZoneInfo("America/Sao_Paulo")
                ),
                "criado_por": "Pessoa de Teste",
                "criado_rf": "000123",
                "alterado_em": None,
                "alterado_por": None,
                "alterado_rf": None,
            }
        ).data

        self.assertEqual(dados["data_inicio"], "2026-07-04")
        self.assertEqual(dados["data_fim"], "2026-09-14")
        self.assertEqual(dados["abrangencia"], "REDE")
        self.assertEqual(dados["tipo_calendario_uuid"], CALENDARIO)
        self.assertTrue(dados["criado_em"].startswith("2026-06-01T10:00"))
        for interno in ("id", "ano_letivo", "modalidade_id"):
            self.assertNotIn(interno, dados)
