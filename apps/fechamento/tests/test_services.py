"""Testes do serviço do app fechamento."""

from datetime import date, datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase, TestCase

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import Aplicacao, ModalidadeTipoCalendario, Periodo
from apps.core.excecoes import ErroDominio
from apps.fechamento.constants import Abrangencia
from apps.fechamento.erros import PeriodoFechamentoError
from apps.fechamento.services import (
    ServicoPeriodoFechamento,
    ServicoReabertura,
)
from apps.fechamento.tests.base_periodos import PeriodoFechamentoApiBase

CALENDARIO = UUID("00000000-0000-0000-0000-000000000001")
REABERTURA = UUID("00000000-0000-0000-0000-000000000002")
USUARIO = UsuarioAuditoria(nome="Pessoa de Teste", rf="000123")
FORA_DA_ABRANGENCIA = ErroDominio("PERMISSION_DENIED", "Fora da abrangência.")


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
            "periodo": Periodo.ANUAL,
        }
        self.repositorio.listar_por_escopo.return_value = _pagina([])
        self.abrangencia = MagicMock(spec=ConferenciaAbrangencia)
        self.servico = ServicoReabertura(
            self.repositorio, abrangencia=self.abrangencia
        )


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
        """A quantidade vem da duração do calendário, não da modalidade."""
        self.repositorio.listar_por_escopo.return_value = _pagina(
            [{"codigo_uuid": REABERTURA, "bimestres": [1]}]
        )
        for periodo, quantidade in (
            (Periodo.ANUAL, 4),
            (Periodo.SEMESTRAL, 2),
        ):
            with self.subTest(periodo=periodo):
                self.repositorio.obter_calendario.return_value = {
                    "id": 7,
                    "ano_letivo": 2026,
                    "modalidade_id": ModalidadeTipoCalendario.EJA,
                    "periodo": periodo,
                }

                resposta = self.servico.listar(
                    {"tipo_calendario_uuid": CALENDARIO}
                )

                self.assertEqual(
                    resposta["itens"],
                    [
                        {
                            "codigo_uuid": REABERTURA,
                            "bimestres": [1],
                            "quantidade_bimestres_calendario": quantidade,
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

    def test_confere_o_escopo_na_abrangencia(self) -> None:
        """Os filtros de DRE e UE passam pela abrangência do usuário."""
        self.servico.listar(
            {
                "tipo_calendario_uuid": CALENDARIO,
                "dre_codigo": "100000",
                "ue_codigo": "",
            }
        )

        self.abrangencia.conferir_visao.assert_called_once_with(
            self.repositorio.obter_calendario.return_value, "100000", None
        )

    def test_fora_da_abrangencia_nao_consulta(self) -> None:
        """A recusa chega ao chamador antes da consulta das reaberturas."""
        self.abrangencia.conferir_visao.side_effect = FORA_DA_ABRANGENCIA

        with self.assertRaises(ErroDominio) as erro:
            self.servico.listar(
                {"tipo_calendario_uuid": CALENDARIO, "dre_codigo": "100000"}
            )

        self.assertIs(erro.exception, FORA_DA_ABRANGENCIA)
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

    def _detalhe(
        self,
        dre: str | None,
        ue: str | None,
        periodo: Periodo = Periodo.ANUAL,
    ) -> dict[str, Any]:
        """Monta a resposta do repositório para o detalhe."""
        return {
            "codigo_uuid": REABERTURA,
            "data_inicio": date(2026, 7, 4),
            "ano_letivo": 2026,
            "modalidade_id": ModalidadeTipoCalendario.EJA,
            "periodo": periodo,
            "dre_codigo": dre,
            "ue_codigo": ue,
        }

    def test_quantidade_vem_da_duracao_do_calendario(self) -> None:
        """EJA semestral tem dois bimestres e EJA anual, quatro."""
        for periodo, quantidade in (
            (Periodo.SEMESTRAL, 2),
            (Periodo.ANUAL, 4),
        ):
            with self.subTest(periodo=periodo):
                self.repositorio.obter_por_uuid.return_value = self._detalhe(
                    None, None, periodo
                )

                detalhe = self.servico.obter(REABERTURA)

                self.assertEqual(
                    detalhe["quantidade_bimestres_calendario"], quantidade
                )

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

    def test_fora_da_abrangencia(self) -> None:
        """O escopo e o calendário da reabertura passam pela abrangência."""
        detalhe = self._detalhe("100000", "900001")
        self.repositorio.obter_por_uuid.return_value = detalhe
        self.abrangencia.conferir_visao.side_effect = FORA_DA_ABRANGENCIA

        with self.assertRaises(ErroDominio) as erro:
            self.servico.obter(REABERTURA)

        self.assertIs(erro.exception, FORA_DA_ABRANGENCIA)
        self.abrangencia.conferir_visao.assert_called_once_with(
            detalhe, "100000", "900001"
        )

    def test_inexistente(self) -> None:
        """Reabertura ausente vira erro de domínio."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as erro:
            self.servico.obter(REABERTURA)

        self.assertEqual(erro.exception.codigo, "REABERTURA_NAO_ENCONTRADA")


class BimestresDaReaberturaTest(TestCase):
    """Confere os bimestres aceitos ao gravar a reabertura."""

    def setUp(self) -> None:
        """Prepara o serviço com o repositório substituído."""
        self.repositorio = MagicMock()
        self.repositorio.listar_periodos_do_escopo.return_value = []
        self.repositorio.inserir.return_value = REABERTURA
        self.repositorio.obter_para_alteracao.return_value = {
            "id": 3,
            "tipo_calendario__codigo_uuid": CALENDARIO,
            "dre_id": None,
            "ue_id": None,
        }
        self.servico = ServicoReabertura(
            self.repositorio,
            abrangencia=MagicMock(spec=ConferenciaAbrangencia),
        )

    def _usar_calendario(self, modalidade: int, periodo: Periodo) -> None:
        """Define o calendário devolvido pelo repositório."""
        calendario = {
            "id": 7,
            "ano_letivo": 2026,
            "modalidade_id": modalidade,
            "periodo": periodo,
        }
        self.repositorio.obter_calendario.return_value = calendario
        self.repositorio.obter_por_uuid.return_value = {
            **calendario,
            "codigo_uuid": REABERTURA,
            "dre_codigo": None,
            "ue_codigo": None,
        }

    def _dados(self, bimestres: list[int]) -> dict[str, Any]:
        """Monta uma reabertura da rede com os bimestres informados."""
        return {
            "tipo_calendario_uuid": CALENDARIO,
            "dre_codigo": None,
            "ue_codigo": None,
            "descricao": "Reabertura de teste",
            "data_inicio": date(2026, 7, 4),
            "data_fim": date(2026, 9, 14),
            "bimestres": bimestres,
        }

    def test_eja_anual_aceita_os_quatro_bimestres(self) -> None:
        """No cadastro e na alteração, EJA anual vai até o 4º bimestre."""
        self._usar_calendario(ModalidadeTipoCalendario.EJA, Periodo.ANUAL)

        cadastrada = self.servico.cadastrar(self._dados([1, 2, 3, 4]), USUARIO)
        alterada = self.servico.alterar(
            REABERTURA, self._dados([1, 2, 3, 4]), USUARIO
        )

        self.assertEqual(cadastrada["quantidade_bimestres_calendario"], 4)
        self.assertEqual(alterada["quantidade_bimestres_calendario"], 4)
        self.repositorio.inserir.assert_called_once()
        self.repositorio.atualizar.assert_called_once()

    def test_semestral_recusa_o_terceiro_bimestre(self) -> None:
        """Fora de EJA e CELP, o semestral também tem só dois bimestres."""
        self._usar_calendario(
            ModalidadeTipoCalendario.FUNDAMENTAL_MEDIO, Periodo.SEMESTRAL
        )

        with self.assertRaises(ErroDominio) as erro:
            self.servico.cadastrar(self._dados([3]), USUARIO)

        self.assertEqual(erro.exception.codigo, "BIMESTRES_INVALIDOS")
        self.repositorio.inserir.assert_not_called()


class ConsultaInternaPeriodoFechamentoTest(SimpleTestCase):
    """Valida o contrato usado por outras regras do microserviço."""

    def setUp(self) -> None:
        """Prepara calendário, períodos e repositório substituído."""
        self.repositorio = MagicMock()
        self.calendario_uuid = uuid4()
        self.periodos_uuid = [uuid4(), uuid4()]
        self.datas = (
            datetime(2026, 2, 1),
            datetime(2026, 4, 30),
            datetime(2026, 7, 1),
            datetime(2026, 9, 30),
        )
        self.repositorio.obter_calendario.return_value = {
            "id": 100,
            "codigo_uuid": self.calendario_uuid,
            "periodo": 2,
        }
        self.repositorio.listar_periodos.return_value = [
            {
                "id": 12,
                "codigo_uuid": self.periodos_uuid[1],
                "bimestre": 2,
                "periodo_inicio": self.datas[2],
                "periodo_fim": self.datas[3],
            },
            {
                "id": 11,
                "codigo_uuid": self.periodos_uuid[0],
                "bimestre": 1,
                "periodo_inicio": self.datas[0],
                "periodo_fim": self.datas[1],
            },
        ]
        self.repositorio.obter_mais_recente.return_value = None
        self.servico = ServicoPeriodoFechamento(repositorio=self.repositorio)

    def test_sem_registro_usa_periodos_escolares(self) -> None:
        """Reproduz o fallback do legado e ordena os bimestres."""
        consulta = self.servico.obter_por_tipo_calendario_sme(
            self.calendario_uuid
        )

        self.assertEqual(consulta["id"], 0)
        self.assertIsNone(consulta["codigo_uuid"])
        self.assertFalse(consulta["eh_registro_existente"])
        self.assertEqual(consulta["aplicacao"], Aplicacao.SGP)
        self.assertEqual(
            [item["bimestre"] for item in consulta["bimestres"]],
            [1, 2],
        )
        self.assertEqual(
            consulta["bimestres"][0]["inicio_fechamento"],
            self.datas[0],
        )
        self.assertEqual(
            consulta["bimestres"][0]["final_fechamento"],
            self.datas[1],
        )
        self.repositorio.obter_mais_recente.assert_called_once_with(
            100, Aplicacao.SGP
        )

    def test_com_registro_devolve_datas_do_fechamento(self) -> None:
        """Não limita as datas internas ao período escolar."""
        fechamento_uuid = uuid4()
        bimestre_uuid = uuid4()
        inicio = datetime(2026, 1, 5)
        final = datetime(2026, 1, 10)
        self.repositorio.obter_mais_recente.return_value = {
            "id": 50,
            "codigo_uuid": fechamento_uuid,
            "dre_id": None,
            "ue_id": None,
            "bimestres": [
                {
                    "id": 70,
                    "codigo_uuid": bimestre_uuid,
                    "periodo_escolar_id": 11,
                    "inicio_fechamento": inicio,
                    "final_fechamento": final,
                }
            ],
        }

        consulta = self.servico.obter_por_tipo_calendario_sme(
            self.calendario_uuid,
            Aplicacao.SONDAGEM_APLICACAO,
        )

        self.assertTrue(consulta["eh_registro_existente"])
        self.assertEqual(consulta["id"], 50)
        self.assertEqual(consulta["codigo_uuid"], fechamento_uuid)
        primeiro = consulta["bimestres"][0]
        self.assertEqual(primeiro["codigo_uuid"], bimestre_uuid)
        self.assertEqual(primeiro["inicio_fechamento"], inicio)
        self.assertEqual(primeiro["final_fechamento"], final)
        self.assertEqual(
            consulta["bimestres"][1]["inicio_fechamento"], self.datas[2]
        )
        self.repositorio.obter_mais_recente.assert_called_once_with(
            100, Aplicacao.SONDAGEM_APLICACAO
        )

    def test_aplicacao_nula_ou_zero_equivale_a_sgp(self) -> None:
        """Mantém a normalização usada pelo endpoint e pelo legado."""
        for aplicacao in (None, 0, "null", ""):
            with self.subTest(aplicacao=aplicacao):
                self.repositorio.reset_mock()

                consulta = self.servico.obter_por_tipo_calendario_sme(
                    self.calendario_uuid,
                    aplicacao,
                )

                self.assertEqual(consulta["aplicacao"], Aplicacao.SGP)
                self.repositorio.obter_mais_recente.assert_called_once_with(
                    100, Aplicacao.SGP
                )

    def test_calendario_ou_periodos_ausentes_geram_erro(self) -> None:
        """Usa os mesmos erros de domínio da consulta HTTP."""
        self.repositorio.obter_calendario.side_effect = ObjectDoesNotExist
        with self.assertRaises(PeriodoFechamentoError) as calendario:
            self.servico.obter_por_tipo_calendario_sme(self.calendario_uuid)
        self.assertEqual(
            calendario.exception.codigo,
            "PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO",
        )

        self.repositorio.obter_calendario.side_effect = None
        self.repositorio.listar_periodos.return_value = []
        with self.assertRaises(PeriodoFechamentoError) as periodos:
            self.servico.obter_por_tipo_calendario_sme(self.calendario_uuid)
        self.assertEqual(
            periodos.exception.codigo,
            "PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS",
        )

    def test_rejeita_quantidade_incompativel_com_o_calendario(self) -> None:
        """Não expõe um calendário anual incompleto."""
        self.repositorio.obter_calendario.return_value["periodo"] = 1

        with self.assertRaises(PeriodoFechamentoError) as erro:
            self.servico.obter_por_tipo_calendario_sme(self.calendario_uuid)

        self.assertEqual(
            erro.exception.codigo,
            "PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES",
        )

    def test_normalizacao_rejeita_booleano_e_texto(self) -> None:
        """Valores que não representam uma aplicação são recusados."""
        for aplicacao in (True, "invalida"):
            with (
                self.subTest(aplicacao=aplicacao),
                self.assertRaises(PeriodoFechamentoError),
            ):
                self.servico.normalizar_aplicacao(aplicacao)

    def test_data_aceita_date_sem_conversao(self) -> None:
        """Uma data já normalizada é mantida ao criar o evento."""
        valor = date(2026, 2, 1)

        self.assertIs(self.servico._data(valor), valor)


class ConsultaInternaPeriodoFechamentoIntegracaoTest(PeriodoFechamentoApiBase):
    """Confere o contrato interno sobre os models reais."""

    def test_fallback_e_fechamento_persistido(self) -> None:
        """Distingue datas escolares de um fechamento cadastrado."""
        servico = ServicoPeriodoFechamento()

        inicial = servico.obter_por_tipo_calendario_sme(
            self.calendario.codigo_uuid
        )
        self.assertFalse(inicial["eh_registro_existente"])
        self.assertEqual(inicial["bimestres"][0]["bimestre"], 1)
        self.assertEqual(inicial["bimestres"][0]["inicio_fechamento"].month, 2)

        fechamento = self._criar_fechamento(
            Aplicacao.SGP,
            inicio="2026-01-05T00:00:00Z",
            final="2026-01-10T00:00:00Z",
        )
        persistido = servico.obter_por_tipo_calendario_sme(
            self.calendario.codigo_uuid
        )

        self.assertTrue(persistido["eh_registro_existente"])
        self.assertEqual(persistido["id"], fechamento.id)
        self.assertEqual(
            persistido["bimestres"][0]["inicio_fechamento"].month, 1
        )
        self.assertEqual(
            persistido["bimestres"][0]["periodo_escolar_uuid"],
            self.periodos[0].codigo_uuid,
        )
