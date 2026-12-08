"""Testes do serviço do app reaberturas."""

from datetime import date
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase

from apps.core.constants import ModalidadeTipoCalendario
from apps.core.excecoes import ErroDominio
from apps.reaberturas.constants import Abrangencia
from apps.reaberturas.services import ServicoReabertura

CALENDARIO = UUID("00000000-0000-0000-0000-000000000001")
REABERTURA = UUID("00000000-0000-0000-0000-000000000002")


def _pagina(itens: list[dict[str, Any]]) -> dict[str, Any]:
    """Monta a resposta do repositório."""
    return {
        "itens": itens,
        "tamanho_pagina": 10,
        "total_itens": len(itens),
        "pagina_atual": 0,
    }


class ServicoReaberturaBase(SimpleTestCase):
    """Prepara o serviço com o repositório substituído."""

    def setUp(self) -> None:
        """Cria o repositório falso e o serviço."""
        self.repositorio = MagicMock()
        self.repositorio.obter_calendario.return_value = {
            "id": 7,
            "ano_letivo": 2026,
            "modalidade_id": ModalidadeTipoCalendario.FUNDAMENTAL_MEDIO,
        }
        self.repositorio.listar_por_escopo.return_value = _pagina([])
        self.servico = ServicoReabertura(self.repositorio)


class ListarTest(ServicoReaberturaBase):
    """Confere a listagem."""

    def test_converte_a_pagina_e_aplica_os_padroes(self) -> None:
        """A página 1 da API é a página 0 do repositório."""
        resposta = self.servico.listar({"tipo_calendario_uuid": CALENDARIO})

        self.repositorio.obter_calendario.assert_called_once_with(
            CALENDARIO, bloquear=False
        )
        self.repositorio.listar_por_escopo.assert_called_once_with(
            7, None, None, 0, 10
        )
        self.assertEqual(resposta["pagina_atual"], 1)

    def test_repassa_escopo_e_limita_o_tamanho(self) -> None:
        """O tamanho nunca passa do máximo."""
        self.servico.listar(
            {
                "tipo_calendario_uuid": CALENDARIO,
                "dre_codigo": "100000",
                "ue_codigo": "900001",
                "pagina_atual": 3,
                "tamanho_pagina": 500,
            }
        )

        self.repositorio.listar_por_escopo.assert_called_once_with(
            7, "100000", "900001", 2, 100
        )

    def test_vazio_vale_todas(self) -> None:
        """DRE e UE vazias viram nulas."""
        self.servico.listar(
            {
                "tipo_calendario_uuid": CALENDARIO,
                "dre_codigo": "",
                "ue_codigo": "",
            }
        )

        self.repositorio.listar_por_escopo.assert_called_once_with(
            7, None, None, 0, 10
        )

    def test_acrescenta_a_quantidade_de_bimestres(self) -> None:
        """Cada item informa a quantidade de bimestres do calendário."""
        self.repositorio.obter_calendario.return_value = {
            "id": 7,
            "ano_letivo": 2026,
            "modalidade_id": ModalidadeTipoCalendario.EJA,
        }
        self.repositorio.listar_por_escopo.return_value = _pagina(
            [{"codigo_uuid": REABERTURA, "bimestres": [1]}]
        )

        resposta = self.servico.listar({"tipo_calendario_uuid": CALENDARIO})

        self.assertEqual(
            resposta["itens"],
            [
                {
                    "codigo_uuid": REABERTURA,
                    "bimestres": [1],
                    "quantidade_bimestres_calendario": 2,
                }
            ],
        )

    def test_ue_sem_dre_e_recusada(self) -> None:
        """A UE só filtra junto com a DRE."""
        with self.assertRaises(ErroDominio) as erro:
            self.servico.listar(
                {"tipo_calendario_uuid": CALENDARIO, "ue_codigo": "900001"}
            )

        self.assertEqual(erro.exception.codigo, "UE_SEM_DRE")
        self.repositorio.obter_calendario.assert_not_called()
        self.repositorio.listar_por_escopo.assert_not_called()

    def test_calendario_inexistente(self) -> None:
        """Sem calendário, nada é listado."""
        self.repositorio.obter_calendario.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as erro:
            self.servico.listar({"tipo_calendario_uuid": CALENDARIO})

        self.assertEqual(erro.exception.codigo, "CALENDARIO_NAO_ENCONTRADO")
        self.repositorio.listar_por_escopo.assert_not_called()


class ObterTest(ServicoReaberturaBase):
    """Confere a consulta."""

    def _detalhe(self, dre: str | None, ue: str | None) -> dict[str, Any]:
        """Monta a resposta do repositório para o detalhe."""
        return {
            "codigo_uuid": REABERTURA,
            "data_inicio": date(2026, 7, 4),
            "ano_letivo": 2021,
            "modalidade_id": ModalidadeTipoCalendario.CELP,
            "dre_codigo": dre,
            "ue_codigo": ue,
        }

    def test_deriva_abrangencia_e_quantidade(self) -> None:
        """Abrangência e quantidade de bimestres vêm calculadas."""
        casos = (
            (None, None, Abrangencia.REDE),
            ("100000", None, Abrangencia.DRE),
            ("100000", "900001", Abrangencia.UE),
        )
        for dre, ue, esperada in casos:
            with self.subTest(abrangencia=esperada):
                self.repositorio.obter_por_uuid.return_value = self._detalhe(
                    dre, ue
                )

                detalhe = self.servico.obter(REABERTURA)

                self.assertEqual(detalhe["abrangencia"], esperada)
                self.assertEqual(detalhe["quantidade_bimestres_calendario"], 4)
                self.assertEqual(detalhe["codigo_uuid"], REABERTURA)

    def test_inexistente(self) -> None:
        """Reabertura ausente vira erro de domínio."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as erro:
            self.servico.obter(REABERTURA)

        self.assertEqual(erro.exception.codigo, "REABERTURA_NAO_ENCONTRADA")
